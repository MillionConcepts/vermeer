
class Param:
    """
    Class for describing the expectations of a paramter passed to a step.
    We check given config parameter values against the param class instance.

    If a config file does not provide a required param value, we check for a
    hardware default in the given hardware file, then check for a default in
    the param instance for the specific step.

    Attributes:
        type: Data type of the parameter (str etc).
        options: If only a limited number of inputs are acceptable, list all
            options.
        is_file: If the parameter should be a path, such as to a calibration
            file.
        required: If the parameter is not required to be filled, set to False.
        param_default: If the parameter for the step can have a default,
            regardless of hardware, image type, etc.
        hardware_default: Keyword for a default param value in a hardware file.
        constraints: Tuple of lambda functiona for checks on the param, such
            as a  min / max value. All constraints must pass.
    """
    def __init__(
            self,
            type,
            options=None,
            is_file=False,
            required=False,
            param_default=None,
            hardware_default=None,
            constraints=(),
    ):
        self.type = type
        self.options = options
        self.is_file = is_file
        self.required = required
        self.param_default = param_default
        self.hardware_default = hardware_default
        self.constraints = constraints

    def check(self, val):
        if type(val) is not self.type:
            return val, (f"expected {self.type.__name__}, "
                         f"got {type(val).__name__}.")
        if self.options and val not in self.options:
            return val, f"{val} not in list of options: {self.options}."
        return val, None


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

    all_steps = {}
    params = {}

    def __init__(
            self,
            step_id,
            params,
            input_refs=None,
            output_refs=None,
    ):
        self.step_id = step_id
        self.params = params
        self.input_refs = input_refs or {}    # dicts of DataRef objects
        self.output_refs = output_refs or {}  # dicts of DataRef objects
        self.inherit = {}

        for key, value in params.items():
            setattr(self, key, value)

    def __init_subclass__(cls, **kwargs):
        """ For every step subclass, load to step registry."""
        super().__init_subclass__(**kwargs)
        name = "".join("_" + c.lower() if c.isupper()
                       else c for c in cls.__name__)
        cls.step_name = name.lstrip("_")
        # this is how we check if a step is a real step
        Step.all_steps[cls.step_name] = cls

    def run(self, **inputs):
        result = self.process(**inputs)
        # check outputs here?
        return result

    # def describe():
    #     # Describe inputs / outputs / parameters of each step for cli
    #     return