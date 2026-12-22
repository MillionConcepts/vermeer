import numpy as np

from ..step import Step
from ..step_args import Input
from ..data_model import ImageModel, TableModel


class LinearityLut(Step):
    """
    Basic correction for image non-linearity using a lookup table (LUT).

    inputs:
        - image: Image data to correct, an ImageModel.
        - lut: A lookup table TableModel with DN and corrected DN columns

    outputs:
        - image: Image data corrected for non-linearity, an ImageModel.
    """
    inputs = {
        "image": Input(ImageModel),
        # column names indicated in the Input are those used in the step
        # processing, and matched to col names via the config if they differ
        "lut": Input(TableModel, columns=("dn", "corrected_dn")),
    }
    outputs = {"image": ImageModel}
    inherit = {"image": "image"}

    def process(self, image, lut):

        table = lut.data.sort_values("dn")
        data = np.interp(image.data, table["dn"], table["corrected_dn"])
        return {"image": ImageModel(data.astype(np.float32))}
