import copy

from ..step import Step
from ..step_args import Input
from ..data_model import ImageModel, TextModel, RawFile


class DecompressNEFHE(Step):
    """
    Decompress an HE* NEF file into an ImageModel and a metadata text file.
    Takes a RawFile input which is not opened before being passed to the step.

    inputs:
        - raw: RawFile input DataModel that contains the filepath to open.

    outputs:
        - image: The decompressed ImageModel.
        - metadata: The metadata from the RawFile input, as a TextModel.
    """
    inputs = {"raw": Input(RawFile)}

    outputs = {
        "image": ImageModel,
        "metadata": TextModel,
    }

    def process(self, raw):
        data, nef_metadata = read_nef(raw.path)
        # keep Metadata model from the RawFile model because it has the
        # metadata keyword mapping
        metadata = copy.deepcopy(raw.metadata)
        text = format_nef_metadata(nef_metadata)
        return {
            "image": ImageModel(data, metadata),
            "metadata": TextModel(text),
        }


def read_nef(path):
    """
    Decompress an HE* NEF file. We will use LibRaw, image 202611.
    Returns (data, nef_metadata): the image as an array, and the metadata as
    a dict.
    """
    raise NotImplementedError("implement NEF HE*")


def format_nef_metadata(nef_metadata):
    """Formats the NEF HE* metadata as a string for writing to a text file. """
    lines = [f"{name}: {value}" for name, value in nef_metadata.items()]
    return "\n".join(lines) + "\n"