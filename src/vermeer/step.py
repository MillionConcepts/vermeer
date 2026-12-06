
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

    def run(self, **inputs):
        return
