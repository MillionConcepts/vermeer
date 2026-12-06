from typing import Literal
from pathlib import Path

from .config_file import PipelineConfig
from .errors import ConfigError
from .data_model import DataModel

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
                    f"{config_error.config.run_ID}_problems.yml")
        problem_path.write_text(str(config_error), encoding="utf-8",)
        if verbose:
            print(f"Problems were identified while evaluating the given config"
                  f" file, {config_file.name}. Problem report written to "
                  f"{problem_path}. "
                  f""
                  f"See the problem report below as well:")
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
            print(f"The given {config_file} is valid, as far as we can tell "
                  f"without running the pipeline. The evaluated config was"
                  f" written out as it will run: {validated_config_path}.")
        return 0

    if run_type == "run":
        if verbose:
            print(f"Making run dir: {pipeline_config.run_directory}.")
        pipeline_config.run_directory.mkdir(parents=True)
        ran_config_path = (pipeline_config.run_directory /
                           f"{config_file.stem}_{pipeline_config.run_ID}.yml")
        try:
            run_pipeline(pipeline_config, verbose)
        finally:
            # write the config, as run by the pipeline, out in yml format
            # in the run folder. this will include any metadata params that
            # were previously only pointers in the validated config.
            ran_config_path.write_text(pipeline_config.make_config_report(),
                                       encoding="utf-8",
                                       )

        return run_pipeline(pipeline_config)

    return 0


def run_pipeline(pipeline_config: PipelineConfig, verbose: bool):
    """
    Run the pipeline, using the plan in a PipelineConfig instance informed
    by the given config file, hardware file, and step defaults.

    During the run, data in use or future use is kept in a dict called data,
    the keys of which are managed by the manifest attribute of PipelineConfig.
    """
    from .data_model import DataModel

    data = {}

    for step in pipeline_config.steps:
        # log start of step with step id and step name

        # load inputs by looking at each DataRef associated with the given step
        step_inputs = {}
        for input_name, input_ref in step.input_refs.items():
            if input_ref not in data:
                # if needed data isn't in data dict, load it
                #TODO: log here
                data[input_ref] = DataModel.read(input_ref.path)
            step_inputs[input_name] = data[input_ref]

        # run the step
        step_outputs = step.process(**step_inputs)
        # deal with errors here / log them

        # clean up inputs if required
        if pipeline_config.optimize_memory:
            data.clear()

        # deal with outputs
        for output_name, output_data in step_outputs.items():
            # check output against output DataRef
            output_ref = step.output_refs[output_name]
            # keep the data in memory only if we need it later
            # write it if need be
            if output_ref.write:
                # keep output path in output_data DataModel too? idk
                output_data.write(output_ref.path)
                # log writing the data
            if output_ref.last_used_by == step.step_id:
                # don't keep in memory if not used again
                continue
            if pipeline_config.optimize_memory:
                # don't keep in memory if we're being careful with memory
                continue
            # otherwise, keep in memory if another step needs it
            data[output_ref] = output_data
            # log end of step
    #TODO: add function to clean up the files, delete those not marked
    # for retention
    return 1




