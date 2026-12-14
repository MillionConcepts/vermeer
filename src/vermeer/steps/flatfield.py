from ..step import Step
from ..step_args import Param, Input
from ..data_model import ImageModel

class FlatField(Step):
    """
    Flat field an image using a pre-existing flat field.

    params:
        -flat_op: How we apply the flat. Takes two options, 'multiply' or
        'divide'. Defaults to value of 'flat_op' in hardware.
    inputs:
        -image: ImageModel. Must be the same shape / size as flat field.
        -flat: ImageModel, defaults to value of 'flat_field' in hardware.
    outputs:
        - image: ImageModel, inherits metadata from input image.

    Example step in a config file:
        - step_id: labflat
          step: flat_field
          inputs:
            image: data.fits

    In this example, the flat_op param and flat input will be set to the
    defaults in the relevant hardware file because they both have
    hardware_default values.
    """
    params = {
        'flat_op': Param(dtype= str,
                        options=('multiply', 'divide'),
                        hardware_default ='flat_op'
                         ),
    }
    inputs = {
        'image': Input(ImageModel),
        'flat': Input(ImageModel, hardware_default='flat_field')
    }
    outputs = {'image': ImageModel}
    inherit = {'image':'image'}

    def process(self, image: ImageModel, flat: ImageModel, flat_op: str):
        if flat_op == 'multiply':
            data = image.data * flat.data
        else:
            data = image.data / flat.data
        return {'image': ImageModel(data, image.metadata)}

    def update_metadata(self, outputs, inputs, params):
        exptime = outputs['image'].get('exposure_time', required=False)
        if exptime is not None:
            outputs['image'].set('exposure_time', exptime)