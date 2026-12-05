from pathlib import Path

class DataRef:
    """
    Class for holding information about input or output files used / produced
    by the pipeline. Doesn't hold the data itself, but is a reference for
    writing it, keeping it in memory, paths, etc.

    Attributes:
        path: where it's stored or where to write it.
        write: write after making?
        retain: keep on disk after pipeline finishes running?
        used_by: every step that takes this as input.
        made_by: step that outputs this, None if pre-made.
        prev_steps: steps applied previously to the input that this output
            directly inherits from. Most useful for tracking the main image
            data & making sure steps had been applied previously.
        data_model: If we expect an ImageModel or TableModel from the file.
    """
    def __init__(
            self,
            path,
            write=True,
            retain=False,
            used_by=None,
            made_by=None,
            prev_steps=None,
            data_model=None,
    ):
            self.path = Path(path)
            self.write = write
            self.retain = retain
            self.used_by = used_by or []
            self.made_by = made_by
            self.prev_steps = prev_steps or []
            self.data_model = data_model

class MetadataRef:
    """
    Class for holding references to metadata from a step's inputs that
    will be used as parameters and are read in at run time (all other step
    params are evaluated ahead of time). The input must be a valid input for
    the given step.

    These are written in the input config file like:
    {input: image.fits, key: EXPTIME} where EXPTIME is in the metadata.
    While loading params from the config file, properly formatted metadata
    dicts are kept in step's params as MetadataRefs.
    """
    def __init__(self, input_name: str, key: str):
        self.input_name = input_name
        self.key = key







