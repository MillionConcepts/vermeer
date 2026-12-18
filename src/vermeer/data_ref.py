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
            browse = None,
    ):
            self.path = Path(path)
            self.write = write
            self.retain = retain
            self.used_by = used_by or []
            self.made_by = made_by
            self.prev_steps = prev_steps or [] # not set or read rn
            self.data_model = data_model
            self.browse = browse

    @property
    def last_used_by(self):
        """ Step that uses this DataRef last."""
        return self.used_by[-1] if self.used_by else None

