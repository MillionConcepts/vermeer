from pathlib import Path
import yaml
import re
from datetime import datetime, timezone
import random

from . import __version__, SCHEMA_DIR, HARDWARE_DIR, METADATA_DIR
from .errors import ConfigError
from .step import Step
from .step_args import Param, MetadataRef
from .data_ref import DataRef
from .data_model import ImageModel
from .metadata import check_metadata_map
from .browse import BROWSE_PARAMS

# WORDS FROM THE CONFIG FILE WE USE FOR STRUCTURING THE CONFIG FILE SCHEMA
# AND ALSO THE PROBLEMS REPORT
# It's easier to keep them here than hard code them all over the place.
CONFIG_FILE = "config_file"
SCHEMA_VERSION = "schema_version"
PIPELINE_SOFTWARE_VERSION = "pipeline_software_version"
CALIBRATION_STEPS = "calibration_steps"
STEP_REQUIREMENTS = "step_requirements"
CALIBRATION_DIRECTORY = "calibration_directory"
DEFAULT_INPUT_DIRECTORY = "default_input_directory"
DEFAULT_OUTPUT_DIRECTORY = "default_output_directory"
HARDWARE_ID = "hardware_id"
METADATA_ID = "metadata_id"
OPTIMIZE_MEMORY = "optimize_memory"
OUTPUT_PREFIX = "output_prefix"
STEP_ID = "step_id"
STEP = "step"
INPUTS = "inputs"
OUTPUTS = "outputs"
RETAIN = "retain"
PARAMS = "params"
BROWSE = "browse"
RUN_ID = "run_ID"
RUN_LOG = "run_log"
FILE = "file"
COLUMNS = "columns"

# file / folder names
RUN_ID_FORMAT = "%Y%m%dT%H%M%SZ"
RUN_DIRECTORY_NAME = "r{run_ID}"
SCHEMA_FILENAME = "config_schema_{schema_version}.yml"
HARDWARE_FILENAME = "{hardware_id}.yml"
METADATA_FILENAME = "{metadata_id}.yml"
DEFAULT_STEP_ID_PREFIX = "step_"
OBSERVATION_ID = "observation_id"

SCHEMA_TYPE_OPTIONS = {
    "str": str,
    "int": int,
    "float": float,
    "bool": bool,
    "list": list,
    "dict": dict,
}

class PipelineConfig:
    """
    Class for the configuration of a whole run. Stores and adds to pipeline
    configurations indicated in the original config file. Supplements with
    defaults in hardware config file or step defaults.

    Many attributes depend on the given config schema file and config file.

    Attributes:
        config_problems: Dict of problems found in the input config during
            validation, keys match the config structure.
        manifest: Holds DataRef objects for all unique input / outputs defined
            in the steps. We add these objects to the 'manifest' while loading
            the steps.
        hardware: Dict of info in a hardware file corresponding to the
            hardware_id in the config file. Empty {} if none / invalid
             hardware_id given.
        metadata_map: For mapping metadata values to label and header keywords.
        browse: Checked browse image settings, config's browse section.
    """
    def __init__(self, config_file):

        # for now, run ID is just date/time and random letters
        timestamp = datetime.now(timezone.utc).strftime(RUN_ID_FORMAT)
        suffix = "".join(random.choices("abcdefghijklmnopqrstuvwxyz", k=6))
        self.run_ID = f"{timestamp}-{suffix}"

        # problems found in the input config during verification get saved with
        # keys matching the config structure.
        self.config_problems = {}

        # this will raise errors if there's problems finding the config file
        # or reading it. nothing else matters if this doesn't work, so we
        # let the error happen for the user.
        self.config_file = Path(config_file).resolve()
        try:
            config = read_yaml(self.config_file)
        except ConfigError as e:
            self.add_problem(CONFIG_FILE, problem=str(e))
            raise self.config_roadblock()

        schema_version = config.get(SCHEMA_VERSION)
        self.schema_version, self.schema = self.get_schema(
            None if schema_version is None else str(schema_version)
        )

        software_version = config.get(PIPELINE_SOFTWARE_VERSION)
        self.software_version = self.check_software_version(
            None if software_version is None else str(software_version)
        )

        # we do not add attributes to the PipelineConfig object that are not
        # defined in the given config schema.
        for key in config:
            if key == RUN_ID:
                # if reading in an old config file, we want a new run id
                continue
            if key not in self.schema:
                self.add_problem(key,
                                 problem=f"{key} not defined in the given "
                                         f"config schema version, "
                                         f"{self.schema_version}."
                                 )

        # for keys in the config schema, check their values match the schema
        # rules and set it as attribute if the checks pass.
        for key, schema_rule in self.schema.items():
                if key in (CALIBRATION_STEPS, STEP_REQUIREMENTS):
                # we don't want to set / check calibration steps here.
                # the Step definitions we check against are not in the
                # config schema file.
                    continue
                value = self.check_config_value(key, schema_rule, config)
                setattr(self, key, value) # allows None rn as values

        # this could be more elegant ...
        if any(key in self.config_problems for key in (
                CALIBRATION_DIRECTORY,
                DEFAULT_INPUT_DIRECTORY,
                DEFAULT_OUTPUT_DIRECTORY)):
            raise self.config_roadblock()

        # each run writes its outputs to its folder in the output dir.
        # if an observation ID was given, all runs in go in that folder in the
        # output folder.
        output_directory = self.default_output_directory
        observation_id = getattr(self, OBSERVATION_ID, None)
        if observation_id is not None:
            output_directory = output_directory / observation_id
        run_folder_name = RUN_DIRECTORY_NAME.format(run_ID=self.run_ID)
        output_prefix = getattr(self, OUTPUT_PREFIX, None)
        if output_prefix:
            run_folder_name = f"{output_prefix}_{run_folder_name}"
        self.run_directory = output_directory / run_folder_name

        # load hardware if a hardware ID is given, otherwise hardware = {}
        self.hardware = self.get_hardware(getattr(self, HARDWARE_ID, None))

        # load the metadata map if available, otherwise metadata_map = {}
        self.metadata_map = self.get_metadata_map(
            getattr(self, METADATA_ID, None)
        )

        # check browse image settings and fill in defaults,
        # otherwise browse = None. In that case, you can't write browse images.
        self.browse = self.get_browse(getattr(self, BROWSE, None))

        # load steps, add each unique input and output file to the manifest
        self.manifest = {}
        self.steps = []
        # get list of calibration_steps from config
        step_list = self.get_cal_steps_from_config(
            config.get(CALIBRATION_STEPS) or None
        )
        # check each step against its Step subclass expectations
        for step_num, step in enumerate(step_list):
            self.add_step(step, step_num)

        # optimize_memory = True is a pipeline setting from the config file
        # that overrides a False write designation for outputs used later in
        # the pipeline to conserve memory (i.e., don't hold in memory between
        # steps)
        if getattr(self, OPTIMIZE_MEMORY, False):
            for dataref in self.manifest.values():
                if dataref.made_by and dataref.used_by:
                    dataref.write = True

        # if there are problems, let 'em know
        if self.config_problems:
            raise self.config_roadblock()


    def get_schema(self, schema_version: str | None):
        """
        Load schema for a config file from the schema ID'd by the config file.
        If there is no given schema, we can't check the rest of the config
        file. Raises an error when the rest of the config cannot be checked.
        """
        if schema_version is None:
            self.add_problem(SCHEMA_VERSION,
                             problem=f"No YAML schema version given. To "
                                     f"further check the given config, please "
                                     f"add a valid {SCHEMA_VERSION}."
                             )
            raise self.config_roadblock()
        # perhaps this path standard should be defined somewhere more obvious
        schema_path = SCHEMA_DIR / SCHEMA_FILENAME.format(
            schema_version=schema_version
        )
        if not schema_path.is_file():
            self.add_problem(SCHEMA_VERSION,
                             problem=f"No schema found at {schema_path}. To "
                                     f"further check the given config, please "
                                     f"add a valid {SCHEMA_VERSION}."
            )
            raise self.config_roadblock()
        try:
            return schema_version, read_yaml(schema_path)
        except ConfigError as e:
            self.add_problem(
                SCHEMA_VERSION,
                problem=f"Schema file can't be read correctly: {e}."
            )
            raise self.config_roadblock()

    def check_software_version(self, software_version: str | None):
        """
        Check input config software version against current software version.
        Raises an error when the rest of the config cannot be checked.
        """
        if software_version is None:
            self.add_problem(PIPELINE_SOFTWARE_VERSION,
                             problem=f"Software version required to proceed."
                             )
            raise self.config_roadblock()
        if software_version != __version__:
            self.add_problem(PIPELINE_SOFTWARE_VERSION,
                             problem=f"Config is for v. {software_version}, "
                                     f"but this is v. {__version__}."
                             )
            raise self.config_roadblock()
        return software_version

    def get_hardware(self, hardware_id: str | None) -> dict:
        """
        Load hardware info as dict from YAML. If no hardware file, return
        empty dict.
        """
        if hardware_id is None:
            # we don't treat this as an error at the moment. you can run a
            # pipeline without a hardware file.
            return {}
        # perhaps this path standard should be defined somewhere more obvious
        hardware_path = HARDWARE_DIR / HARDWARE_FILENAME.format(
            hardware_id=hardware_id
        )
        if not hardware_path.is_file():
            self.add_problem(
                HARDWARE_ID,
                problem=f"Hardware code {hardware_id} is not a valid"
                        f"hardware file ({hardware_path}) in"
                        f" {HARDWARE_DIR}. Checking the rest of the config"
                        f" as though there is no hardware file."
            )
            return {}
        try:
            return read_yaml(hardware_path)
        except ConfigError as e:
            self.add_problem(
                HARDWARE_ID,
                problem=f"Hardware file can't be read correctly: {e}. "
                        f"Checking the rest of the config as though there is"
                        f" no hardware file."
            )
            return {}

    def get_metadata_map(self, metadata_id: str | None) -> dict:
        """
        Load the metadata map as dict from YAML. Used for mapping vermeer
        metadata keyword used in each step's update_metadata method that
        maps to label and FITS HDR keywords.
        """
        if metadata_id is None:
            # you can run a pipeline without a metadata map, but steps can't
            # get or set metadata then
            return {}
        metadata_map_path = METADATA_DIR / METADATA_FILENAME.format(
            metadata_id=metadata_id
        )
        if not metadata_map_path.is_file():
            self.add_problem(
                METADATA_ID,
                problem=f"Metadata map {metadata_id} is not a valid "
                        f"metadata map file ({metadata_map_path}) in "
                        f"{METADATA_DIR}."
            )
            return {}
        try:
            metadata_map = read_yaml(metadata_map_path)
        except ConfigError as e:
            self.add_problem(
                METADATA_ID,
                problem=f"Metadata map file can't be read correctly: {e}."
            )
            return {}
        for problem in check_metadata_map(metadata_map):
            self.add_problem(METADATA_ID, problem=problem)
        return metadata_map

    def get_browse(self, config_browse: dict | None) -> dict | None:
        """
        Check the config's browse settings against BROWSE_PARAMS and fill in
        defaults. Currently, you can't write browse images without filling out the
        browse section.

        Modeled after get_params.
        """
        if config_browse is None:
            return None
        for key in config_browse:
            if key not in BROWSE_PARAMS:
                self.add_problem(BROWSE, key,
                                 problem="Not a valid browse setting.")
        browse = {}
        for key, param in BROWSE_PARAMS.items():
            if key in config_browse:
                value = config_browse[key]
            elif not param.required:
                continue
            elif param.param_default is not None:
                value = param.param_default
            else:
                self.add_problem(BROWSE, key,
                                 problem="Required browse setting, and there's"
                                         " no default to use.")
                continue
            value, problem = param.check(value)
            if problem:
                self.add_problem(BROWSE, key, problem=problem)
                continue
            browse[key] = value
        if ("low_percentile" in browse and "high_percentile" in browse
                and browse["low_percentile"] >= browse["high_percentile"]):
            self.add_problem(BROWSE, "low_percentile",
                             problem="Must be less than high_percentile.")
        return browse

    def check_hardware(
            self,
            value,
            step_id,
            in_or_par,
            key,
    ):
        """
        Check if an input or param is pointing to a hardware value. If it's
        not, return the original value. If it is, check if it's an available
        hardware value and return it.

        We accept any variation of:
            - HARDWARE[HARDWARE_KEY]
            - hardware[HARDWARE_KEY]
            - Hardware[HARDWARE_KEY]

        Arguments:
            value: Whatever the config file says for the input or param value.
            step_id: step ID we are checking, for problem logging.
            in_or_par: input or param, for problem logging.
            key: key of input or param value, for problem logging.
        """
        if value in ("hardware[]", "HARDWARE[]", "Hardware[]", "Hardware",
                     "hardware", "HARDWARE"):
            self.add_problem(
                CALIBRATION_STEPS, step_id, in_or_par, key,
                problem=f"{value} needs to point at a key in the "
                        f"hardware file, like HARDWARE[KEY_NAME]."
            )
            return None
        elif not (isinstance(value, str) and value.startswith(
                ("hardware[", "HARDWARE[", "Hardware["))
                and value.endswith("]")
        ):
            return value
        hardware_key = value[len("hardware["):-1]

        #TODO: this is case sensitive re hardware keys. we could change that
        # if we want.
        if hardware_key not in self.hardware:
            self.add_problem(
                CALIBRATION_STEPS, step_id, in_or_par, key,
                problem=f"{hardware_key} is not a valid key in the hardware "
                        f"file."
                )
            return None
        return self.hardware[hardware_key]

    def get_cal_steps_from_config(self, cal_steps: list | str | None):
        """ Get list of calibration steps from the config file, if given. """
        if cal_steps is None:
            self.add_problem(CALIBRATION_STEPS,
                             problem="No calibration step list is given, we"
                                     "can't run a pipeline with no steps."
                             )
            return []
        if type(cal_steps) != list:
            self.add_problem(CALIBRATION_STEPS,
                             problem=f"Calibration steps are not written as a "
                                     f"list. See {self.schema_version} schema "
                                     f"file in {SCHEMA_DIR}"
                             )
            return []
        if len(cal_steps) == 0:
            self.add_problem(CALIBRATION_STEPS,
                             problem="You can't run a pipeline with no steps."
                             )
            return []
        return cal_steps

    def add_step(self, step, step_num):
        """
        For a given step in the list of calibration steps, evaluate it and add
        it to the list of steps.

        We check that each step:
            - points to a valid step subclass
            - should have a unique step_id
            - check params, inputs, and outputs defined in the config file
              against those in the Step subclass and fill in defaults where
              applicable
                - unique inputs and outputs are added to self.manifest as
                  DataRef objects
                - check that expected inputs exist or will exist by the time
                  this step runs
        """
        # a step must be a dict of step keys
        if not isinstance(step, dict):
            self.add_problem(CALIBRATION_STEPS,
                             DEFAULT_STEP_ID_PREFIX+str(step_num),
                             problem=f"Each step must be a mapping, got: "
                                     f"{step!r}."
                             )
            return
        # evaluate step_id, or set one if not given
        if STEP_ID not in step:
            step_id = DEFAULT_STEP_ID_PREFIX+str(step_num)
        else:
            step_id = step[STEP_ID]
            if step_id in [s.step_id for s in self.steps]:
                step_id = DEFAULT_STEP_ID_PREFIX+str(step_num)+"_"+step[STEP_ID]
                self.add_problem(
                    CALIBRATION_STEPS, step_id, STEP_ID,
                    problem=f"Duplicate step_id assigned for this step, a "
                            f"previous step also used {step[STEP_ID]}. Step"
                            f" was renamed to {step_id}."
                )
        for key in step.keys():
            if key == RUN_LOG:
                # this would be in an earlier run output, we don't care about it now
                continue
            if key not in self.schema[CALIBRATION_STEPS][STEP_REQUIREMENTS]:
                self.add_problem(CALIBRATION_STEPS, step_id, key,
                                 problem=f"{key} is not a valid input for a "
                                         f"calibration step."
                                 )
        # use "step" key to point to a Step subclass, if there isn't a valid
        # one, don't proceed with add_step to the step list
        step_name = step.get(STEP) or None
        if step_name is None:
            self.add_problem(CALIBRATION_STEPS, step_id, STEP,
                             problem=f"No '{STEP}' key listed for this step. "
                                     f"We don't know what Step subclass to "
                                     f"use. This step will not be further "
                                     f"evaluated."
                             )
            return
        step_class = Step.all_steps.get(step_name)
        if step_class is None:
            self.add_problem(CALIBRATION_STEPS, step_id, STEP,
                             problem=f"{step_name} is not a known step "
                                     f"subclass. This step will not be further"
                                     f" evaluated."
                             )
            return

        # check any step requirements, like a specific package version etc
        for problem in step_class.check_requirements():
            self.add_problem(
                CALIBRATION_STEPS, step_id, STEP,
                problem=problem
            )

        # get params, inputs, and outputs from the step desc in the config file
        # and compare against its step class. Fill defaults where applicable.
        inputs = self.get_inputs(
            step_class,
            step.get(INPUTS) or {},
            step_id
        )
        outputs = self.get_outputs(
            step_class,
            step.get(OUTPUTS) or {},
            step.get(RETAIN) or {},
            step.get(BROWSE) or {},
            step_id,
        )
        params = self.get_params(
            step_class,
            step.get(PARAMS) or {},
            inputs,
            step_id
        )
        # append an instance of the step class to the steps list
        self.steps.append(
            step_class(
            step_id,
            params,
            inputs,
            outputs,
        ))

    def get_inputs(
            self,
            step_class: Step,
            config_inputs: dict,
            step_id: str,
    ):
        """
        Check inputs in config against step class definitions, use defaults
        if required parameters are not filled in. Inputs must already exist,
        or **will** exist by the time the step runs.
        """
        # check config keys are in step class definition of inputs
        for key in config_inputs:
            if key not in step_class.inputs:
                self.add_problem(
                    CALIBRATION_STEPS, step_id, INPUTS, key,
                    problem=f"{key} is not a valid input key for "
                            f"{step_class.step_name}."
                )
        cleaned_inputs = {}
        for key, step_input in step_class.inputs.items():
            column_map = {}
            if key in config_inputs:
                input_file = config_inputs[key]
                if isinstance(input_file, dict):
                    column_map = self.check_columns(
                        input_file, step_input, step_id, key
                    )
                    input_file = input_file.get(FILE)
            elif not step_input.required:
                # if it's not required, and they don't indicate a file or to
                # use a hardware default, don't fill it
                continue
            elif step_input.hardware_default in self.hardware:
                # if a hardware default is used, it will get evaluated in
                # check_hardware like a config file hardware designation
                input_file = f"HARDWARE[{step_input.hardware_default}]"
            else:
                self.add_problem(
                    CALIBRATION_STEPS, step_id, INPUTS, key,
                    problem=f"{key} is required input, but was not given, nor"
                            f" is there a hardware default."
                    )
                continue
            input_file = self.check_hardware(input_file, step_id, INPUTS, key)
            if input_file is None:
                continue
            if not isinstance(input_file, str):
                self.add_problem(
                    CALIBRATION_STEPS, step_id, INPUTS, key,
                    problem=f"Input must be a file name, got {input_file}."
                )
                continue
            input_file, extension = self.check_for_extension(
                input_file, step_id, key,
            )
            dataref = self.find_ref(
                input_file, extension, step_input.model_type, step_id, key
            )
            if dataref is None:
                continue
            dataref.used_by.append(step_id)
            cleaned_inputs[key] = (dataref, extension, column_map)
        return cleaned_inputs

    def check_columns(
        self,
        config_input,
        step_input,
        step_id,
        key
    ):
        """
        Check inputs that are TableModels for column mappings that map column
        names from the input table to the column names expected by the step.
        If no column names are indicated, we assume the column names match
        those used by the step.
        """
        for part in config_input:
            if part not in (FILE, COLUMNS):
                self.add_problem(
                    CALIBRATION_STEPS, step_id, INPUTS, key,
                    problem=f"{part} isn't a valid mapping for an input. "
                            f"An input written as a mapping has a {FILE} and, "
                            f"for table inputs, you can indicate {COLUMNS}."
                )
        if config_input.get(FILE) is None:
            self.add_problem(
                CALIBRATION_STEPS, step_id, INPUTS, key,
                problem=f"An input written as a mapping needs a {FILE}. A "
                        f"mapping is a key: value pair in a YAML file."
            )

        columns = config_input.get(COLUMNS) or {}
        if not isinstance(columns, dict):
            self.add_problem(
                CALIBRATION_STEPS, step_id, INPUTS, key,
                problem=f"{COLUMNS} must map each column name required by the "
                        f"step to its column name in the table. For example:"
                        f" 'flux: flux_measurement'."
            )
            return {}

        column_map = {}
        for name, input_col_name in columns.items():
            if name not in step_input.columns:
                all_cols = (", ".join(step_input.columns) or
                            "no cols named by the step")
                self.add_problem(
                    CALIBRATION_STEPS, step_id, INPUTS, key,
                    problem=f"{name} isn't a column this step requires from "
                            f"{key}. It requires: {all_cols}."
                )
            elif not isinstance(input_col_name, str) or not input_col_name:
                self.add_problem(
                    CALIBRATION_STEPS, step_id, INPUTS, key,
                    problem=f"Column {name} must be given the corresponding "
                            f"column name in the input table, got "
                            f"{input_col_name!r}."
                )
            else:
                column_map[name] = input_col_name
        for problem in check_file_columns(step_input.columns, column_map):
            self.add_problem(CALIBRATION_STEPS, step_id, INPUTS, key,
                             problem=problem)
        return column_map

    def get_outputs(
            self,
            step_class: Step,
            config_outputs: dict,
            config_retain: dict,
            config_browse: dict,
            step_id: str,
    ):
        """
        Check outputs in config against step class output definitions, use
        default filepaths if required parameters are not filled in. Output
        files may or may not be written, they also may or may not be kept in
        memory. Image outputs can also get a browse image, written next to
        the output with the browse file format as its suffix.
        """
        # check config keys are in step class definition of outputs
        for key in config_outputs:
            if key not in step_class.outputs:
                self.add_problem(
                    CALIBRATION_STEPS, step_id, OUTPUTS, key,
                    problem=f"{key} is not a valid output key of "
                            f"{step_class.step_name}."
                )
        # check keys in retain are valid and true or false
        for key in config_retain:
            if key not in step_class.outputs:
                self.add_problem(
                    CALIBRATION_STEPS, step_id, RETAIN, key,
                    problem=f"Not a valid output of {step_class.step_name}, "
                            f"can't retain."
                )
            if not isinstance(config_retain.get(key), bool):
                self.add_problem(
                    CALIBRATION_STEPS, step_id, RETAIN, key,
                    problem="Retain policy must be 'true' or 'false'."
                )
        # check outputs against what is planned for browse images
        for key in config_browse:
            if key not in step_class.outputs:
                self.add_problem(
                    CALIBRATION_STEPS, step_id, BROWSE, key,
                    problem=f"Not a valid output of {step_class.step_name}, "
                            f"can't browse."
                )
            elif not issubclass(step_class.outputs[key], ImageModel):
                self.add_problem(
                    CALIBRATION_STEPS, step_id, BROWSE, key,
                    problem="Browse images can only be made of image outputs."
                )
            if not isinstance(config_browse.get(key), bool):
                self.add_problem(
                    CALIBRATION_STEPS, step_id, BROWSE, key,
                    problem="Browse must be 'true' or 'false'."
                )
            elif config_browse[key] and self.browse is None:
                self.add_problem(
                    CALIBRATION_STEPS, step_id, BROWSE, key,
                    problem=f"No top-level {BROWSE} settings to make the "
                            f"browse image with."
                )
        # load configured or raise problem if outputs aren't present
        cleaned_outputs = {}
        for key in step_class.outputs:
            if key in config_outputs:
                # if the config gives an output path to use
                path = (self.run_directory / config_outputs[key]).resolve()
                #TODO: add a check on the output file type suffix used by the
                # given output name
            else:
                # if the config doesn't give an output path to use, make unique
                # one for step & output & with a prefix
                path = self.get_output_path(
                    step_id, key, step_class.outputs[key]
                )
            if not path.is_relative_to(self.run_directory.resolve()):
                self.add_problem(
                    CALIBRATION_STEPS, step_id, OUTPUTS, key,
                    problem=f"Outputs must be inside the run directory, not: "
                            f"{path}."
                )
                continue
            if path in self.manifest:
                prev_dataref = self.manifest[path]
                if prev_dataref.made_by:
                    # case in which an output path is already the output path
                    # for another step
                    self.add_problem(
                        CALIBRATION_STEPS, step_id, OUTPUTS, key,
                        problem=f"This output path would overwrite "
                                f"{prev_dataref.made_by}'s output {path}."
                    )
                else:
                    # case in which an output path is already the input path
                    # for a previous step
                    self.add_problem(
                        CALIBRATION_STEPS, step_id, OUTPUTS, key,
                        problem=f"{path} is already read in as input by "
                                f"{prev_dataref.used_by}."
                    )
                # don't make a new data ref for a preexisting one
                continue
            # browse image path, if this output gets one
            browse_path = None
            if (config_browse.get(key) is True and self.browse
                    and "file_format" in self.browse):
                browse_path = path.with_suffix(
                    "." + self.browse["file_format"]
                )
            ref = DataRef(path,
                          made_by=step_id,
                          retain=config_retain.get(key, False),
                          data_model=step_class.outputs[key],
                          browse=browse_path,
                          )
            self.manifest[path] = ref
            cleaned_outputs[key] = ref
        return cleaned_outputs

    def get_params(
            self,
            step_class: Step,
            config_params: dict,
            inputs: dict,
            step_id: str,
    ):
        """
        Check parameter against step class definitions, use defaults if
        required parameter are not filled in.
        """
        cleaned_params = {}
        for key in config_params:
            # it's possible a parameter key was misspelled etc., we don't want
            # people to think their config file is working as expected when a
            # default is being set instead
            if key not in step_class.params:
                self.add_problem(
                    CALIBRATION_STEPS, step_id, PARAMS, key,
                    problem=f"Not a valid param of {step_class.step_name}."
                )

        for key, param in step_class.params.items():
            # config param value -> if required -> check hardware default ->
            # check for param default
            if key in config_params:
                value = config_params[key]
            elif not param.required:
                continue
            elif param.hardware_default in self.hardware:
                # treat a default hardware param the same as the user inputting
                # a hardware reference
                value = f"HARDWARE[{param.hardware_default}]"
            elif param.param_default is not None:
                value = param.param_default
            else:
                # no fallbacks found for required param that wasn't set
                self.add_problem(
                        CALIBRATION_STEPS, step_id, PARAMS, key,
                        problem="Required param, and there's no default to "
                                "use."
                    )
                continue
            value = self.check_hardware(value, step_id, PARAMS, key)
            if value is None:
                continue
            value = self.check_param(param, value, inputs, step_id, key)
            if value is None:
                continue
            cleaned_params[key] = value
        return cleaned_params

    def check_param(self, param: Param, value, inputs, step_id, key):
        """
        Compare a param's given value against what we expect.

        Returns a param value, None if there's a problem, or a MetadataRef
        if the given param will be evaluated from input metadata at run time.
        """
        if isinstance(value, dict):
            # check for a metadata reference, instead of a straight param
            # value. check against the input values (strings) given in the
            # inputs of the config, not the full DataRefs of the validated
            # inputs.
            if not (len(value) == 2 and "input" in value and "key" in value):
                self.add_problem(
                    CALIBRATION_STEPS, step_id, PARAMS, key,
                    problem=f"To reference metadata in a param, the dict must"
                            f"indicate an 'input' and a 'key' for the metadata"
                            f"value."
                )
                return None
            if value["input"] not in inputs:
                self.add_problem(
                    CALIBRATION_STEPS, step_id, PARAMS, key,
                    problem=f"Input value for a param value in metadata must"
                            f" be an input given for this step."
                )
                return None
            return MetadataRef(value["input"], value["key"])
        # check param with .check from Param class
        value, problem = param.check(value)
        if problem:
            self.add_problem(
                CALIBRATION_STEPS, step_id, PARAMS, key,
                problem=problem
            )
            return None
        return value

    def check_for_extension(self, input_file:str, step_id:str, key:str):
        """
        If a pre-existing input file requires a key to point to the correct
        data in a FITS file or the correct PDR object, etc., the user can
        define that key in brackets: filename[KEY] in the filename passed as
        input in the config file.
        """
        if "[" not in input_file and "]" not in input_file:
            return input_file, None
        parsed = re.fullmatch(
            r"(?P<file>[^\[\]]+)\[(?P<extension>[^\[\]]+)\]", input_file
        )
        if parsed is None:
            # input file name is bad and will probably pick up a problem later
            self.add_problem(CALIBRATION_STEPS, step_id, INPUTS, key,
                             problem=f"Given filename for the input, {input_file} "
                                     f"has brackets but no clear extension."
                             )
            return input_file, None
        return parsed['file'], parsed['extension']

    def find_ref(self, input_file, extension, data_model, step_id, input_name)\
            -> DataRef | None:
        """
        Check if an input key ref exists in the manifest, which at this point
        consists of all inputs / outputs of previous steps. Or if the file
        already exists.

        Return DataRef object in self.manifest if it's a valid input or output.
        Otherwise, returns None.
        """
        # check manifest for case in which the input is the output of a
        # previous step
        output_path = (self.run_directory / input_file).resolve()
        prev_dataref = self.manifest.get(output_path)
        if prev_dataref is not None:
            return prev_dataref

        # check for input file in given inputs folder + cal folder
        input_path = Path(input_file)
        for folder in (getattr(self, DEFAULT_INPUT_DIRECTORY),
                       getattr(self, CALIBRATION_DIRECTORY)
                       ):
            if (folder / input_path).is_file():
                input_path = (folder / input_path).resolve()

        # if an input file has already been used by a previous step, it will
        # be in the manifest
        if input_path not in self.manifest:
            self.manifest[input_path] = DataRef(input_path, write=False)
        if not input_path.is_file():
        # input file cannot be found / doesn't exist from previous step
            self.add_problem(
                CALIBRATION_STEPS, step_id, INPUTS, input_name,
                problem=f"File {input_path} doesn't exist. Check spelling, "
                        f"directories, or previous step output paths."
            )
            return None
        return self.manifest[input_path]

    def get_output_path(self, step_id, key, model_type):
        """
        Default output paths are a combo of the step and output key defined
        by step class. Use output prefix at beginning if defined in config
        file. Suffix is the output model_type's suffix (.fits for images etc.).
        """
        prefix = getattr(self, OUTPUT_PREFIX, None)
        filename = f"{prefix}_{step_id}_{key}{model_type.suffix}" if prefix \
            else f"{step_id}_{key}{model_type.suffix}"
        return (self.run_directory / filename).resolve()

    def check_config_value(self, key, schema_rule, config):
        """
        Check one top-level key against its schema rule. Returns its value,
        or None if there's nothing to set: it has a problem (recorded at the
        key), or it's optional with no default.
        """
        if key in config:
            value = config[key]
        elif schema_rule.get("required", False):
            if "default" in schema_rule:
                value = schema_rule["default"]
            else:
                self.add_problem(key, problem="Required, but not given.")
                return None
        # elif "default" in schema_rule:
        #     value = schema_rule["default"]
        else:
            # optional and no default (ex: output_prefix)
            return None
        value, problem = self.check_config_type(value, schema_rule["type"])
        if problem:
            self.add_problem(key, problem=problem)
            return None
        return value

    def check_config_type(self, config_value, config_type):
        """
        Check type of given config against config YAML. Reference a dict
        of types written as strings because types in the YAML are written
        as strings.
        """
        # path case
        if config_type == "Path":
            if not isinstance(config_value, str):
                return config_value, (
                    f"Expected a path, got {type(config_value).__name__}."
                )
            return Path(config_value), None
        # other types that aren't paths
        if type(config_value) is not SCHEMA_TYPE_OPTIONS[config_type]:
            return config_value, (
                f"Expected {config_type}, got {type(config_value).__name__}."
            )
        return config_value, None

    ### FUNCTIONS FOR REPORTING PROBLEMS ###

    def config_roadblock(self):
        """
        A ConfigError with all collected config_problems as a problems report.
        The problems report is most readable in YAML, but we could also
        print to terminal.
        """
        return ConfigError(
            self.make_config_problems_report(),
            run_ID=self.run_ID,
            problems=self.make_config_problems_report(run_info=True),
        )

    def add_problem(self, *keys, problem):
        """
        Add problems to self.config_problems, can use multiple keys to indicate
        location in config_problems dict to match format of config file.

        Keys can't hold problems AND nested dicts. So, for example,
        config_problems['step_name'] can't have an error message and also hold
        parameter errors at config_problems['step_name']['params']['bias_sub'].
        """
        initial_dict = self.config_problems
        for key in keys[:-1]:
            initial_dict = initial_dict.setdefault(key, {})
        initial_dict.setdefault(keys[-1], []).append(problem)

    def make_config_problems_report(self, run_info=True):
        """
        Format problems from self.config_problems with basic run info for
        writing to a YAML file.

        Parameters:
            run_info: If False, don't include run metadata like
                config_file name.
        """
        if run_info:
            problem_report = {
                "run_ID": self.run_ID,
                "config_file": str(self.config_file),
                "pipeline_version": str(__version__),
                "problems": self.config_problems,
            }
        else:
            problem_report = {"problems": self.config_problems}
        return yaml.safe_dump(
            problem_report, sort_keys=False, default_flow_style=False
            )

    ### FUNCTIONS FOR WRITING THE CONFIG AS EVALUATED DURING PipelineConfig ###

    def make_config_report(self):
        """
        Format the config, as evaluated in PipelineConfig, like the given
        schema, and return so it can be written to YAML. Useful for viewing
        full paths, default names of files, what default params have evaluated
        to etc.

        The report can be run again as a config file.
        """
        config_report = {}

        config_report[RUN_ID] = self.run_ID

        for key in self.schema:
            if key == CALIBRATION_STEPS:
                continue
            value = getattr(self, key, None)
            if value is None:
                # optional and not given, so leave it out like the config did
                continue
            if isinstance(value, Path):
                value = str(value.resolve())
            config_report[key] = value

        config_report[CALIBRATION_STEPS] = []
        for step in self.steps:
            inputs = {}
            for name, (ref, extension, column_map) in step.input_refs.items():
                path = self.report_path(ref.path)
                inputs[name] = path if extension is None else \
                    f"{path}[{extension}]"
                if column_map:
                    inputs[name] = {FILE: inputs[name],
                                    COLUMNS: dict(column_map)}
            step_report = {
                STEP_ID: step.step_id,
                STEP: step.step_name,
                PARAMS: {name: param_for_report(value)
                         for name, value in step.param_vals.items()},
                INPUTS: inputs,
                OUTPUTS: {name: self.report_path(ref.path)
                          for name, ref in step.output_refs.items()},
                RETAIN: {name: ref.retain
                         for name, ref in step.output_refs.items()},
                BROWSE: {name: True
                         for name, ref in step.output_refs.items()
                         if ref.browse is not None},
            }
            # include step run info if applicable. include STARTED and
            # COMPLETED
            if step.run_log["status"] != "NOT_RUN":
                step_report[RUN_LOG] = step.run_log
            config_report[CALIBRATION_STEPS].append(step_report)

        return yaml.safe_dump(config_report, sort_keys=False)

    def report_path(self, path):
        """
        Path to write in the config report: outputs and inputs that were
        previous outputs are stripped to just the filename so the config output
        could be run again.
        """
        run_directory = self.run_directory.resolve()
        if path.is_relative_to(run_directory):
            return str(path.relative_to(run_directory))
        return str(path)


def check_file_columns(columns, column_map):
    """
    We rename cols in a copy of the table to match what the processing step
    calls the columns. Therefore, the same column can't be renamed two
    different things. If that's something we want in the future, we will need
    to duplicate the columns and then rename.
    """
    users = {}
    for name in columns:
        users.setdefault(column_map.get(name, name), []).append(name)
    return [
        f"File column {file_name} is given for {', '.join(names)}. Each "
        f"required step column needs a unique matching column in the input "
        f"table."
        for file_name, names in users.items() if len(names) > 1
    ]


def param_for_report(value):
    """
    Param can be a value or a MetadataRef. Return the value as it is for
    YAML outputs, so it keeps its type.
    """
    if isinstance(value, MetadataRef):
        if value.value is not None:
            # if the value has been evaluated during the run, use actual value
            return value.value
        # otherwise indicate where we plan to look for the value with the
        # input / key pair
        return {"input": value.input_name, "key": value.key}
    else:
        return value


def read_yaml(yaml_path):
    """Use pyyaml to read in config files, schema files etc. in YAML."""
    if not yaml_path.is_file():
        raise ConfigError(f"No file was found at: {yaml_path}")
    try:
        config = yaml.safe_load(yaml_path.read_text())
    except yaml.YAMLError as e:
        # pyyaml specific errors
        raise ConfigError(f"{yaml_path} is not valid YAML: {e}") from e
    if not isinstance(config, dict):
        raise ConfigError(f"{yaml_path} did not load as a valid dict.")
    return config
