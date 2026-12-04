
from typing import Literal
from config_file import PipelineConfig

def execute_pipeline(
    run_type: Literal["validate", "run"],
    config_file: str,
    verbose: bool = False,
):

    # build PipelineConfig class from config file
    pipeline_config = PipelineConfig(config_file)

    if pipeline_config.config_problems:
        # write problems to an output file. if there are errors just reading
        # the config file, those will have raised a ConfigError
        if verbose:
            print(f"Problems were identified while validating the config file."
                  f" Writing pipeline problems to "
                  f"{pipeline_config.problem_report_path}.")
        pipeline_config.write_problems()

    # write modified config / config to be used by pipeline out as well
    if verbose:
        print(f"Writing the modified config file to "
              f"{pipeline_config.modified_config_path}.")
    #TODO: make a writer to output the modified config / pipeline_config
    # in YAML format that's 1:1 with input (ie we could read it back in).
    # some attributes would have to be ignored? like run_id? not sure what to
    # do about that.

    if run_type == "validate":
        # exit here, we don't want to actually run the pipeline
        return 1

    if run_type == "run":
        return run_pipeline(pipeline_config)



def run_pipeline(pipeline_config: PipelineConfig):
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




