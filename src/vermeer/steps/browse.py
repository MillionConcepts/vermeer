import numpy as np
from PIL import Image

from ..step import Step
from ..step_args import Param, Input
from ..data_model import ImageModel
from ..errors import PipelineError

BROWSE_FORMATS = {"png": "PNG", "tiff": "TIFF"}

class BrowseImage(Step):
    """
    Write any number of input ImageModels to browse images in the output
    directory. Applies a linear stretch and percentile clip.

    params:
        - file_format: If you want a PNG or TIFF.
        - dpi: Image resolution requirement
        - low_percentile: Minimum percentile value to use for clipping.
        - high_percentile: Maximum percentile value to use for clipping.
        - resample: What method to use for resampling when max_size is set.
        - max_size: Max dimension for output image.
    inputs:
        - ImageModel(s)
    outputs:
        - image: ImageModel(s)
    """
    params = {
        "file_format": Param(
            dtype=str,
            options=("png", "tiff"),
        ),
        "dpi": Param(
            dtype=int,
            param_default=150,
            constraints=((lambda x: x > 0, "greater than 0"),),
        ),
        "low_percentile": Param(
            dtype=float,
            param_default=1.0,
            constraints=((lambda x: 0 <= x <= 100, "between 0 and 100"),),
        ),
        "high_percentile": Param(
            dtype=float,
            param_default=99.0,
            constraints=((lambda x: 0 <= x <= 100, "between 0 and 100"),),
        ),
        "resample": Param(
            dtype=str,
            options=("nearest", "box", "bilinear", "bicubic", "lanczos"),
            param_default="nearest",
        ),
        "max_size": Param(
            dtype=int,
            required=False,
            constraints=((lambda x: x > 0, "greater than 0"),),
        ),
    }

    any_inputs = Input(ImageModel)
    outputs = {}

    def process(self, file_format: str, dpi: int, low_percentile: float,
                high_percentile: float, resample: str,
                max_size: int | None = None, **images
                ):
        for name, image in images.items():
            data = shape_output(image.data, name)
            data = stretch(data, low_percentile, high_percentile)
            browse = Image.fromarray(data)
            if max_size is not None:
                browse.thumbnail((max_size, max_size),
                                 Image.Resampling[resample.upper()])
            path = self.run_directory / f"{self.step_id}_{name}.{file_format}"
            browse.save(path, format=BROWSE_FORMATS[file_format],
                        dpi=(dpi, dpi))
        return {}


def shape_output(data, name):
    """
    Deal with 2 or 3 (color channels) dim images.
    """
    data = np.asarray(data, dtype=float)
    if data.ndim == 2:
        return data
    if data.ndim == 3 and data.shape[2] == 3:
        return data
    if data.ndim == 3 and data.shape[0] == 3:
        return np.moveaxis(data, 0, -1)
    raise PipelineError(
        f"Input '{name}' has shape {data.shape}. Browse images need to be a 2D"
        f" image or have 3 color channels."
    )


def stretch(data: np.ndarray, low_percentile: float,
            high_percentile: float
):
    """
    Clip and stretch browse data. Return as 8-bit.
    """
    finite = data[np.isfinite(data)]
    low, high = np.percentile(finite, [low_percentile, high_percentile])
    if high == low:
        return data
    else:
        scaled = (data - low) / (high - low)
    scaled = np.nan_to_num(scaled, nan=0.0, posinf=1.0, neginf=0.0)
    scaled = np.clip(scaled, 0, 1)
    return np.round(scaled * 255).astype(np.uint8)