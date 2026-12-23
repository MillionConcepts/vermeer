from typing import Literal
from pathlib import Path
import warnings
from datetime import datetime, timezone

from .pipeline_config import PipelineConfig
from .errors import ConfigError
from .step import Step
from .browse import write_browse

def execute_pipeline(
    run_type: Literal["validate", "run"],
    config_file: Path,
    verbose: bool = True,
):
    """
    Arguments:
        run_type:
            - Validate: Check the given config file.
            - Run: Check the given config file (do Validate) and, if no
              problems arise, run the pipeline.
        config_file: Name or path of config file.
        verbose: Default True, if pipeline should announce what it's doing.

    Returns:
        0 if pipeline was successful, 1 if not successful.
    """

    # build PipelineConfig class from the given config file
    try:
        pipeline_config = PipelineConfig(config_file)
    except ConfigError as config_error:
        # problems that arise while configuring PipelineConfig are collected
        # and formatted like the config file
        problem_path = (config_file.parent /
                    f"{config_file.stem}_problems.yml")
        problem_path.write_text(str(config_error), encoding="utf-8",)
        if verbose:
            print(f"\nProblems were found in {config_file.name}.\n"
                  f"A problem report was written to: {problem_path}\n")
            print(config_error.problems)
        return 1

    if run_type == "validate":
        # Someone running validate will either receive a yml file of problems
        # or a yml file of the config file as it would be run. Types won't be
        # right, however, because it's all written from a string.
        validated_config_path = (config_file.parent /
                           f"{config_file.stem}_validated.yml")
        validated_config_path.write_text(pipeline_config.make_config_report(),
                                        encoding="utf-8",
                                         )
        if verbose:
            print(f"\n{config_file.name} is valid, as far as we can tell "
                  f"without running the pipeline.\n"
                  f"The evaluated config was written to: "
                  f"{validated_config_path}\n")
        return 0

    if run_type == "run":
        if verbose:
            print(f"Making run dir: {pipeline_config.run_directory}.")
        # no overwriting allowed
        pipeline_config.run_directory.mkdir(parents=True, exist_ok=False)
        ran_config_path = (pipeline_config.run_directory /
                           f"{config_file.stem}_{pipeline_config.run_ID}.yml")
        try:
            failed_steps = run_pipeline(pipeline_config, verbose)
            if verbose:
                if failed_steps:
                    print(f"The following step IDs failed: {failed_steps}.")
        finally:
            # write the config, as run by the pipeline, out in yml format
            # in the run folder. this will include any metadata params that
            # were previously only pointers in the validated config.
            if verbose:
                print(f"Writing the config, as it ran, to {ran_config_path}.")
            ran_config_path.write_text(
                pipeline_config.make_config_report(),
                encoding="utf-8",
            )
        if failed_steps:
            # report a run with failures, esp for batch mode
            return 1
    return 0


def run_pipeline(pipeline_config: PipelineConfig, verbose: bool):
    """
    Run the pipeline, using the plan in a PipelineConfig instance informed
    by the given config file, hardware file, and step defaults.

    During the run, data in use or future use is kept in a dict called data.

    A step that fails won't stop the run, but there may be a cascading failure
    of steps if step inputs that follow are output from the failed step.
    """

    data = {}
    # track all step_ids that fail, to avoid running other steps that use
    # outputs from a failed step
    failed_steps = set()

    for step in pipeline_config.steps:
        if verbose:
            print(f"Running {step.step_id}, {step.step_name}.")

        # don't bother going further if we know an input won't exist
        missing = [name for name, (data_ref, ext, column_map)
                   in step.input_refs.items()
                   if data_ref.made_by in failed_steps]
        if missing:
            failed_steps.add(step.step_id)
            step.run_log["status"] = "FAILED"
            step.run_log["errors"].append(
                f"Missing input from an earlier step: {', '.join(missing)}."
            )
            continue

        with warnings.catch_warnings(record=True) as warn:
            warnings.simplefilter("always")
            # resource warnings from PDR lazy load?
            warnings.simplefilter("ignore", ResourceWarning)
            try:
                step.run_log["start_time"] = (
                    datetime.now(timezone.utc).isoformat(timespec="microseconds"))
                step.run_log["status"] = "STARTED"

                run_step(step, data, pipeline_config.metadata_map,
                         pipeline_config.browse)

                step.run_log["status"] = "COMPLETED"

            except Exception as error:
                step.run_log["errors"].append(
                    f"{type(error).__name__}: {error}"
                )
                step.run_log["status"] = "FAILED"
                if verbose:
                    print(f"{step.step_id} failed. See step run_log after "
                          f"pipeline run is complete.")
                failed_steps.add(step.step_id)

        step.run_log["warnings"] = list(dict.fromkeys(
                f"{w.category.__name__}: {w.message}" for w in warn
            ))
        # stop time is out of the try / except block to log a stop time even
        # if there are problems
        step.run_log["stop_time"] = (
            datetime.now(timezone.utc).isoformat(timespec="microseconds"))

        # optimize_memory means minimal data in memory between steps
        if pipeline_config.optimize_memory:
            data.clear()
        else:
            # remove data we're not using again
            for data_ref, ext in list(data):
                if data_ref.last_used_by in (None, step.step_id):
                    del data[(data_ref, ext)]

    del data # should be empty at this point

    if not (failed_steps and pipeline_config.retain_on_failure):
        if verbose:
            print("Cleaning up unwanted outputs.")
        clean_up_outputs(pipeline_config)

    return failed_steps


def run_step(step: Step, data: dict, metadata_map: dict, browse: dict):
    """
    Load or find a steps inputs, run it via the Step run method, and keep
    or write outputs as appropriate. Params that are metadata refs get
    loaded in Step run. Inputs are read with the metadata map, so steps can
    get and set their metadata by vermeer name. Outputs marked for browse
    also get a browse image, made with the config's browse settings.
    """
    # load inputs by looking at each DataRef associated with the given step
    step_inputs = {}
    for input_name, (input_ref, ext, column_map) in step.input_refs.items():
        if (input_ref, ext) not in data:
            # read each input as the DataModel type the step expects
            model_type = step.inputs[input_name].model_type
            data[(input_ref, ext)] = model_type.read(input_ref.path, ext,
                                                     metadata_map)
        step_inputs[input_name] = data[(input_ref, ext)]

    step_outputs = step.run(**step_inputs)

    for output_name, output_data in step_outputs.items():
        output_ref = step.output_refs[output_name]
        # write output data
        if output_ref.write:
            output_data.write(output_ref.path)
        # write any browse outputs
        if output_ref.browse is not None:
            write_browse(output_data, output_ref.browse, **browse)
        # keep in data until we evaluate if we need it later
        data[(output_ref, None)] = output_data

def clean_up_outputs(pipeline_config: PipelineConfig):
    """
    Clean up the output files in the manifest, as indicated by their DataRef
    attributes.
        - If made_by is None, this is a pre-existing file, and we don't delete
            it. This Is A Very Important Rule!
        - If not marked for retention (DataRef retain) in the config file,
            delete it.
    """
    for data_ref in pipeline_config.manifest.values():
        if data_ref.made_by and data_ref.write and not data_ref.retain:
            # unlink is a very sanitized way to say DELETE
            data_ref.path.unlink(missing_ok=True)
