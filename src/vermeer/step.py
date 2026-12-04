
class Param:
    """
    Class for describing the expectations of a parameter passed to a step.
    We check given config parameter values against the param class instance.

    Generally Params are single values (a string, an int, etc.). They are not
    images or tables. Those should be labeled as Inputs for a Step.

    If a config file does not provide a required param value, we check for a
    hardware default in the given hardware file, then check for a default in
    the param instance for the specific step.

    Attributes:
        type: Data type of the parameter (str etc.).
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
            type,
            options=None,
            required=True,
            param_default=None,
            hardware_default=None,
            constraints=(),
    ):
        self.type = type
        self.options = options
        self.required = required
        self.param_default = param_default
        self.hardware_default = hardware_default
        self.constraints = constraints

    def check(self, val):
        """
        Check a given param value is valid against its param description.
        """
        if type(val) is not self.type:
            return val, (f"expected {self.type.__name__}, "
                         f"got {type(val).__name__}.")
        if self.options and val not in self.options:
            return val, f"{val} not in list of options: {self.options}."
        for constraint in self.constraints:
            try:
                valid = constraint(val)
            except Exception as e:
                print(e)
                # logging / error handling here
        return val, None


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
    """
    #TODO: Because Param also has hardware_default, may be worthwhile to make
    #   Param and Input subclasses of some broader class like StepInputs
    def __init__(self, datamodel, required=True, hardware_default=None):
        self.datamodel = datamodel
        self.required = required
    #TODO: do we want required to take precedence over hardware_default?
    #   if there is a hardware default, but it's not required, what do we do?
        self.hardware_default = hardware_default


class Step:
    """
    Base class for processing steps. Based on STPIPE Step Class for JWST.

    Attributes:
        step_id: Unique ID for each Step instance. Meant to differentiate
            between steps when the same step is run multiple times in a config
            file.
        params: Dict of Param objects. All parameters for running the step.
        input_refs: Input files to run the step.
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

    def __init_subclass__(cls, **kwargs):
        """ For every step subclass, load to step registry."""
        super().__init_subclass__(**kwargs)
        name = "".join("_" + c.lower() if c.isupper()
                       else c for c in cls.__name__)
        cls.step_name = name.lstrip("_")
        # this is how we check if a step is a real step
        Step.all_steps[cls.step_name] = cls

    # rn orchestrator goes straight to step instance process
    # def run(self, **inputs):
    #     result = self.process(**inputs)
    #     # check outputs here?
    #     return result

    # def describe():
    #     # Describe inputs / outputs / parameters of each step for cli
    #     return