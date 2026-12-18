import numpy as np
from PIL import Image
from pathlib import Path

from .step_args import Param
from .errors import PipelineError
from .data_model import ImageModel

PILLOW_FORMATS = {"png": "PNG", "tiff": "TIFF"}

#TODO: we could make Browse it's own class, which would make a little more
# sense possible because of our list of Params, which is similar to the
# way each Step is formatted (although Browse wouldn't be a step).
# We COULD go back to having browse be a step itself, but then it seems
# annoying to write browse as an explicit step every time you want a browse
# image.
BROWSE_PARAMS = {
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


def write_browse(
        model: ImageModel,
        path: Path,
        file_format: str,
        dpi: int,
        low_percentile: float,
        high_percentile: float,
        resample: str,
        max_size: int | None = None,
        ):
    """
    Write browse images for a given input ImageModel, using the params
    laid out in the browse section of the config file.
    """
    data = shape_output(model.data, path)
    data = stretch(data, low_percentile, high_percentile)
    browse = Image.fromarray(data)
    if max_size is not None:
        browse.thumbnail((max_size, max_size),
                         Image.Resampling[resample.upper()])
    browse.save(path, format=PILLOW_FORMATS[file_format], dpi=(dpi, dpi))

def shape_output(data, path):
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
        f"Input '{path}' has shape {data.shape}. Browse images need to be a 2D"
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