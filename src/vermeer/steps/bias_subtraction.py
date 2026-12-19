from typing import Any

import numpy as np

from ..step import Step
from ..step_args import Param, Input
from ..data_model import ImageModel
from ..errors import PipelineError

class BiasSubtraction(Step):
    """
    Remove the offset (bias) from an ImageModel via a bias frame or value.

    params:
        - bias_level: A single bias value, optional.
        - method: To bias subtract with a single bias value or with a bias
            frame. Options: value or frame.
    inputs:
        - image: The image to bias subtract.
        - bias_frame: The bias frame to subtract. Should be same dims as image.
    outputs:
        - image: The bias subtracted image.
    """

    params = {
        "method": Param(
            dtype=str,
            options=("value", "frame"),
            param_default="value",
        ),
        "bias_level": Param(
            dtype=int,
            param_default=0,
            hardware_default="bias_level",
            constraints=((lambda x: x >= 0, "0 or more"),),
        ),
    }

    inputs = {
        "image": Input(ImageModel),
        "bias_frame": Input(
            ImageModel,
            required=False,
            hardware_default='bias_frame'
        ),
    }
    outputs = {"image": ImageModel}
    inherit = {"image": "image"}

    def process(self,
                image: ImageModel,
                method: str,
                bias_level: int,
                bias_frame: ImageModel,
    ):
        if method == "value":
            image_debiased = image.data - bias_level
        elif method == "frame":
            image_debiased = image.data - bias_frame.data
        else:
            # shouldn't get here is config checking went well
            raise PipelineError("Image could not be debiased.")
        return {"image": ImageModel(image_debiased)}
