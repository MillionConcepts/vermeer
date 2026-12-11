from ..step import Step
from ..step_args import Param, Input
from ..data_model import ImageModel

class ExposureTime(Step):
    """
    Divide data by the exposure time. Really, you could use this to divide
    data by any scalar value.

    Params:
        - exptime: Exposure time.

    Inputs:
        - image: Image data to correct, an ImageModel.

    Outputs:
        - image: Image data in counts per unit of time (probably seconds),
        inherits metadata from input image.

    Example step in a config file:
        - id: convert_to_cps
          step: exposure_time
          params:
            exptime: {input: image, key: EXPTIME}
          inputs:
            image: data.fits
    Here we are pointing to a keyword in the image, data.fits, metadata for
    the exposure time.
    """
    params = {
        'exptime': Param(dtype=float,
                         constraints=((lambda x: x > 0, "greater than zero"),
                        )
                         ),
    }
    inputs = {'image': Input(ImageModel)}
    outputs = {'image': Input(ImageModel)}

    def process(self, image: ImageModel, exptime: float):
        data = image.data / exptime
        return {'image': ImageModel(data, image.metadata)}

