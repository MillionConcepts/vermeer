# Classes for argument types that are used to run a step (Input, Param, and
# MetadataRef, which is a type of param)

#TODO: Perhaps Param and Input should be subclasses of a larger step args
# class? They both have required, hardware_default, etc

from .data_model import DataModel
from .errors import MetadataError

class Param:
    """
    Class for describing the expectations of a parameter passed to a step.
    We check given config parameter values against the param class instance.

    Generally Params are single values (a string, an int, etc.). They are not
    images or tables. Those should be labeled as Inputs for a Step. A param
    can also hold a pointer to metadata of an input file until evaluated when
    the step runs.

    If a config file does not provide a required param value, we check for a
    hardware default in the given hardware file, then check for a default in
    the param instance for the specific step.

    Attributes:
        dtype: Data type of the parameter (str etc.).
        options: If only a limited number of inputs are acceptable, list all
            options.
        required: If the parameter is not required to be filled, set to False.
        param_default: If the parameter for the step can have a default,
            regardless of hardware, image type, etc.
        hardware_default: Keyword for a default param value in a hardware file.
        constraints: Tuple of lambda function for checks on the param, such
            as a  min / max value. All constraints must pass.
    """
    def __init__(
            self,
            dtype,
            options=None,
            required=True,
            param_default=None,
            hardware_default=None,
            constraints=(),
    ):
        self.dtype = dtype
        self.options = options
        self.required = required
        self.param_default = param_default
        self.hardware_default = hardware_default
        self.constraints = constraints
#TODO: add unit attribute and checks for some steps
    def check(self, val):
        """
        Check a given param value is valid against its param description.
        """
        if type(val) is not self.dtype:
            return val, (f"expected {self.dtype.__name__}, "
                         f"got {type(val).__name__}.")
        if self.options and val not in self.options:
            return val, f"{val} not in list of options: {self.options}."
        for constraint, constraint_desc in self.constraints:
            try:
                valid_val = constraint(val)
            except Exception as e:
                return val, f"The param must be {constraint_desc}: {e}."
            if not valid_val:
                return val, f"The param must be {constraint_desc}."
        return val, None


class MetadataRef:
    """
    Class for holding references to metadata from a step's inputs that
    will be used as parameters and are read in at run time (all other step
    params are evaluated ahead of time). The input must be a valid input for
    the given step.

    These are written in the input config file like:
    {input: image, key: exposure_time} where exposure_time is a vermeer name
    in the metadata map.
    While loading params from the config file, properly formatted metadata
    dicts are kept in step's params as MetadataRefs.

    Attributes:
        input_name: Name of input the metadata derives from.
        key: Vermeer name of the metadata value we want, from the metadata
            map.
        value: When the value for the Param is read in from input name + key
            at run time, we set the value. This is for reporting back what
            value was used.
    """
    def __init__(self, input_name: str, key: str):
        self.input_name = input_name
        self.key = key
        self.value = None

    def retrieve_metadata_val(self, input_data_model: DataModel, param: Param):
        """
        Get the metadata value from the input DataModel's Metadata and check
        against the Param definition.

        Finds the metadata val by vermeer name match in the metadata map,
        and raises a MetadataError if it's not in the map / not in the metadata
        """
        try:
            value = input_data_model.metadata.get(self.key)
        except MetadataError as e:
            return None, str(e)
        # could be a string when it should be a float, etc.
        try:
            value = param.dtype(value)
        except (TypeError, ValueError):
            return None, (f"{self.key} = {value} can't be read as the expected"
                          f" datatype: {param.dtype.__name__}.")

        # check value against param check because this wasn't done during the
        # initial PipelineConfig
        value, problem = param.check(value)
        if problem is None:
            self.value = value
        return value, problem


class Input:
    """
    Class for describing what we expect in an input file (much like Param,
    above). These are for tables or images used by steps.

    Attributes:
        model_type: How we expect the input file to load (ndarray = ImageModel,
            or TableModel for pandas DataFrame).
        required: Is this file input required?
        hardware_default: keyword for a default file name in a hardware file.
            Ex: 'flat_field' for a flatfield file. Same as hardware_default
            in Param.
        ndim: Num of dims the step can take for this input. Grayscale is 2,
            color is 3 ec. Both are acceptable by default.
        columns: Required columns in a TableModel input, listed as 'vermeer'
            names. Column names are checked during a run after loading the
            table.
    """
    def __init__(self,
                 model_type: type[DataModel],
                 required=True,
                 hardware_default=None,
                 ndim=(2,3),
                 columns=(),
                 ):
        self.model_type = model_type  #TODO: make this attribute name match DataRef
        self.required = required
        self.hardware_default = hardware_default
        self.ndim = ndim
        self.columns = columns
