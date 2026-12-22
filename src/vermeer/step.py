import copy
from datetime import datetime, timezone
from typing import Any

from .step_args import MetadataRef
from .errors import PipelineError
from .data_model import ImageModel, TableModel

class Step:
    """
    Base class for processing steps. Based on STPIPE Step Class for JWST.

    Attributes:
        step_id: Unique ID for each Step instance. Meant to differentiate
            between steps when the same step is run multiple times in a config
            file.
        params: Dict of Param objects. All parameters for running the step.
        input_refs: Input files to run the step, {input name: (DataRef,
            extension, column_map)}. column_map is for tables, {vermeer name:
            name in the file}. Columns not in it are expected to have the
            vermeer names already.
        output_refs: Output files.
        inherit: What outputs inherit metadata from what inputs.
    """

    # for collecting step names across all subclasses
    all_steps = {}

    params = {}
    inputs = {}
    outputs = {}
    inherit = {}
    hardware_inputs = {}

    def __init__(
            self,
            step_id,
            param_vals,
            input_refs=None,
            output_refs=None,
    ):
        self.step_id = step_id
        self.param_vals = param_vals
        self.input_refs = input_refs or {}    # dicts of DataRef objects
        self.output_refs = output_refs or {}  # dicts of DataRef objects

        # for tracking run info when pipeline_config runs
        self.run_log = {
            "status": "NOT_RUN",
            "start_time": None,
            "stop_time": None,
            "warnings": [],
            "errors": [],
        }

    def __init_subclass__(cls, **kwargs):
        """ For every step subclass, load to step registry."""
        super().__init_subclass__(**kwargs)
        name = "".join("_" + c.lower() if c.isupper()
                       else c for c in cls.__name__)
        cls.step_name = name.lstrip("_")
        # this is how we check if a step is a real step
        Step.all_steps[cls.step_name] = cls

    def run(self, **inputs):
        """
        Take inputs, load metadata parameters when needed, and pass inputs
        and parameters to the subclass to process.

        Collects params in a new dict before passing to process because we
        don't want to overwrite any MetadataRefs with just the value
        """

        params = {}
        # retrieve metadata values & pass all params to the step in params{}
        for name, value in self.param_vals.items():
            if isinstance(value, MetadataRef):
                metadata_ref = value
                value, problem = metadata_ref.retrieve_metadata_val(
                    input_data_model=inputs[metadata_ref.input_name],
                    param=self.params[name],
                )
                if problem is not None:
                    # going to assume if a param is being set to a specific
                    # metadata value, then we don't want to use a default value
                    # when there's an error
                    raise PipelineError(f"Param {name} has a problem: "
                                        f"{problem}")
            params[name] = value

        # check input image dims against allowed num of dims
        for name, model in inputs.items():
            if (isinstance(model, ImageModel) and
                    model.data.ndim not in self.inputs[name].ndim):
                raise PipelineError(f" Input {name} has {model.data.ndim} axes"
                                    f" but {self.step_name} only allows "
                                    f"{self.inputs[name].ndim} axes.")

        # table inputs: process sees the step's columns by their vermeer
        # names, whatever the file calls them
        for name, model in inputs.items():
            columns = self.inputs[name].columns
            if isinstance(model, TableModel) and columns:
                data_ref, ext, column_map = self.input_refs[name]
                inputs[name] = with_vermeer_columns(
                    model, columns, column_map, name
                )

        #TODO: check input and outputs are correct DataModel type.
        results = self.process(**inputs, **params)

        # copy metadata for outputs who inherit metadata from an input
        for output_name, input_name in self.inherit.items():
            if input_name in inputs:
                results[output_name].metadata = copy.deepcopy(
                    inputs[input_name].metadata
                )

        self.update_metadata(
            {name: model.metadata for name, model in results.items()},
            {name: model.metadata for name, model in inputs.items()},
            params,
        )

        # all output metadata gets basic history dict.
        history = {
            "step_id": self.step_id,
            "step": self.step_name,
            "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        for model in results.values():
            model.metadata.history.append(history)

        return results

    def process(self,  *args: Any, **kwargs: Any):
        """ Process methods are written in the step subclasses. """
        raise NotImplementedError(f"{self.step_name} has no process method. "
                                  f"This may not be a valid processing step. ")

    def update_metadata(self, outputs, inputs, params):
        """
        Written by step subclasses that say what metadata needs updating.
        """
        pass

    @classmethod
    def check_requirements(cls) -> list[str]:
        """
        During validation, check for step-specific run requirements, like a
        specific package version needed for that step.

        Class method because we call it on the class while checking the config,
        before there is a step instance.
        """
        return []

    @classmethod
    def describe(cls) -> str:
        """ Describe a step briefly, including inputs / outputs / params."""

        description = ["\n", cls.summary() or "No step description available."]

        # describe inputs
        description.append("\nInputs:")
        for name, step_input in cls.inputs.items():
            required = "required" if step_input.required else "optional"
            description.append(
                f"  {name}: "
                f"\n    model_type: {step_input.model_type.__name__}"
                f"\n    required? {required}"
                f"\n    hardware default: {step_input.hardware_default}")
            if issubclass(step_input.model_type, ImageModel):
                description.append(f"\n    dimensions: {step_input.ndim}")
            if step_input.columns:
                description.append(
                    f"    columns: {', '.join(step_input.columns)}"
                )
        # describe outputs
        description.append("\nOutputs:")
        for name, model_type in cls.outputs.items():
            description.append(f"  {name}: {model_type.__name__}")

        # describe params
        description.append("\nParams:")
        for name, param in cls.params.items():
            required = "required" if param.required else "optional"
            description.append(
                f"  {name}: "
                f"\n    dtype: {param.dtype.__name__}"
                f"\n    required? {required}"
                f"\n    default: {param.param_default}"
                f"\n    hardware default: {param.hardware_default}")
            if param.options:
                description.append(f"    options: {param.options}")
            for _, constraint_desc in param.constraints:
                description.append(f"    constraint: must be {constraint_desc}")

        return "\n".join(description)

    @classmethod
    def summary(cls) -> str:
        """ First line of a step's docstring, for list_steps and describe."""
        return (cls.__doc__ or "").strip().split("\n")[0]


def with_vermeer_columns(model, columns, column_map, input_name):
    """
    A copy of a TableModel with the step's columns renamed to their vermeer
    names. A copy, because the same table may be in memory for other steps,
    which can map its columns differently.

    Arguments:
        model: the TableModel input.
        columns: vermeer names of the columns the step uses.
        column_map: {vermeer name: name in the file} from the config. A
            column it doesn't map is expected to have the vermeer name.
        input_name: for error messages.
    """
    file_names = {name: column_map.get(name, name) for name in columns}
    # each column needs its own file column: a column the config doesn't map
    # uses its own name, so mapping another column to that name would take it
    users = {}
    for name, file_name in file_names.items():
        users.setdefault(file_name, []).append(name)
    shared = {file_name: names for file_name, names in users.items()
              if len(names) > 1}
    if shared:
        raise PipelineError(
            f"Input {input_name}: "
            + "; ".join(f"file column {file_name} is given for "
                        f"{', '.join(names)}"
                        for file_name, names in shared.items())
            + ". Each column needs its own file column."
        )
    missing = [file_name for file_name in file_names.values()
               if file_name not in model.data.columns]
    if missing:
        raise PipelineError(
            f"Input {input_name} has no column(s) {', '.join(missing)}. Its "
            f"columns are: {', '.join(map(str, model.data.columns))}."
        )
    renames = {file_name: name for name, file_name in file_names.items()
               if file_name != name}
    # renaming a column to a name another column already has would leave
    # two columns with that name
    clashes = [name for name in renames.values()
               if name in model.data.columns and name not in renames]
    if clashes:
        raise PipelineError(
            f"Input {input_name} already has a column called "
            f"{', '.join(clashes)}, so another column can't be renamed to it."
        )
    return TableModel(model.data.rename(columns=renames), model.metadata,
                      model.extension)