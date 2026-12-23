import copy
import rawpy

from ..errors import PipelineError
from ..metadata import Metadata
from ..step import Step
from ..step_args import Input
from ..data_model import ImageModel, TextModel, RawFile


class DecompressZ9(Step):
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
        image, nef_metadict = read_nef(raw.path)
        # keep Metadata model from the RawFile model because it has the
        # metadata keyword mapping
        nef_metadata = format_nef_metadata(raw.metadata, nef_metadict)
        text = nef_metadata_to_text(nef_metadict)
        return {
            "image": ImageModel(image, nef_metadata),
            "metadata": TextModel(text),
        }

    @classmethod
    def check_requirements(cls):
        if rawpy.libraw_version < (0, 23, 0):
            return [f"rawpy is using LibRaw {rawpy.libraw_version}, which "
                    f"can't decode HE* NEF files. It needs LibRaw 0.23.0 "
                    f"(snapshot 202611) or later."]
        return []


def read_nef(path):
    """
    Decompress an HE* NEF file. We use LibRaw, image 202611.
    Returns (data, nef_metadata): the image as an array, and the metadata as
    a dict.
    """
    try:
        raw_output = rawpy.imread(str(path))
    except rawpy.LibRawFileUnsupportedError as error:
        raise PipelineError(
            f"LibRaw (via rawpy) can't decode {path.name}, unsupported "
            f"filetype. Error: {error}"
        )

    except rawpy.LibRawError as error:
        raise PipelineError(f"LibRaw couldn't read {path.name},"
                            f" {type(error).__name__}: {error}" )
    except Exception as error:
        raise PipelineError(f"Couldn't decode {path.name}, {error}.")

    with raw_output:

        image = raw_output.raw_image.copy()

        # now metadata collection....

        # various RawPy attributes holding metadata:
        sizes = raw_output.sizes
        other = raw_output.other
        lens = raw_output.lens

        nef_metadict = {
            # what we used to open the file
            "libraw_version": str(rawpy.libraw_version),
            "rawpy_version": str(rawpy.__version__),

            # sizes
            "units": "DN",
            "raw_height": sizes.raw_height,
            "raw_width": sizes.raw_width,
            "visible_height": sizes.height,
            "visible_width": sizes.width,
            "iheight": sizes.iheight,
            "iwidth": sizes.iwidth,
            "pixel_aspect": sizes.pixel_aspect,
            "top_margin": sizes.top_margin,
            "left_margin": sizes.left_margin,
            "crop_top_margin": sizes.crop_top_margin,
            "crop_left_margin": sizes.crop_left_margin,
            "crop_width": sizes.crop_width,
            "crop_height": sizes.crop_height,
            "flip": sizes.flip,

            # other info
            "iso_speed": other.iso_speed,
            "shutter_speed": other.shutter_speed,
            "aperture": other.aperture,
            "focal_length": other.focal_length,
            "timestamp": other.timestamp,
            "shot_order": other.shot_order,
            "artist": other.artist,

            # lens info
            "lens_model": lens.model,
            "lens_make": lens.make,
            "min_focal": lens.min_focal,
            "max_focal": lens.max_focal,

            # raw info
            # black and white balance
            "auto_whitebalance": raw_output.auto_whitebalance,
            "white_level": raw_output.white_level,
            "black_level_per_channel": raw_output.black_level_per_channel,
            "black_level_ch1":  raw_output.black_level_per_channel[0],
            "black_level_ch2": raw_output.black_level_per_channel[1],
            "black_level_ch3": raw_output.black_level_per_channel[2],
            "black_level_ch4": raw_output.black_level_per_channel[3],
            "camera_white_level_per_channel": raw_output.camera_white_level_per_channel,
            "camera_whitebalance": raw_output.camera_whitebalance,
            "daylight_whitebalance": raw_output.daylight_whitebalance,
            # colors!
            "color_desc": raw_output.color_desc,
            "color_matrix": raw_output.color_matrix,
            "num_colors": raw_output.num_colors,
            "raw_colors": raw_output.raw_colors,
            "raw_pattern": raw_output.raw_pattern,
            "rgb_xyz_matrix": raw_output.rgb_xyz_matrix,
            "tone_curve": raw_output.tone_curve,
        }

    return image, nef_metadict


def format_nef_metadata(
        rawfile_metadata: Metadata,
        nef_metadict: dict
) -> Metadata:
    """
    Make a Metadata object for decoded NEF files with the Metadata map
    from the input RawFile, and the decoded NEF metadata. We are not using
    'inherit' because this is a step that reads metadata, not copies and
    modifies it.

    We only need the RawFile Metadata object to get the appropriate metadata
    map.
    """
    metadata = copy.deepcopy(rawfile_metadata)

    vermeer_names = {
        entry["nef"]: name
        for name, entry in metadata.metadata_map.items()
        if "nef" in entry and "fits" in entry
    }

    for nef_name, value in nef_metadict.items():
        if nef_name not in vermeer_names:
            # we don't have a mapping for this NEF metadict value to a FITS hdr
            continue
        if value is None or value == "":
            continue
        metadata.set(vermeer_names[nef_name], value)
    return metadata


def nef_metadata_to_text(nef_metadata):
    """Formats the NEF HE* metadata as a string for writing to a text file. """
    lines = [f"{name}: {value}" for name, value in nef_metadata.items()]
    return "\n".join(lines) + "\n"
