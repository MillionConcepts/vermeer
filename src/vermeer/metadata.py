import warnings
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from astropy.io import fits

from . import __version__
from .errors import MetadataError

PDS = "pds"
FITS = "fits"

#TODO: right now we can't read in bools from the XML bc they are text / str
# not bools. we can only indicate in a metadata file that something is a
# str, int, float. otherwise we could use SCHEMA_TYPE_OPTIONS in
# pipeline_config
METADATA_TYPES = {
    "str": str,
    "int": int,
    "float": float,
}


class Metadata:
    """
    Class for managing metadata. There are two main metadata locations:
        - any input's PDS label
        - and input or output that's an ImageModel with a FITS header

    Attributes:
        header: header of a FITS file, empty if not a FITS file.
        primary_header: primary header of a FITS file, empty if not a FITS
            file.
        label: label metadata. None if there's no label.
        label_namespaces: for matching prefixes in a PDS label to the shortened
            version, for example 'img': 'http: pds.nasa.gov/pds4/img/v1',
        metadata_map: maps vermeer keywords to label names and header names
            for the given set of norms, like a hardware file but for metadata.
        metadata_path: for error messages to name the file the error came from.
        history: for tracking the processing steps that have been applied to
            a model.
    """

    def __init__(
            self,
            header=None,
            label=None,
            label_namespaces=None,
            metadata_map=None,
            metadata_path=None,
            primary_header=None
    ):
        self.header = header if header is not None else fits.Header()
        self.primary_header = primary_header
        self.label = label
        self.label_namespaces = label_namespaces \
            if label_namespaces is not None else {}
        self.metadata_map = metadata_map if metadata_map is not None else {}
        self.metadata_path = metadata_path
        self.history = []  # for basic info we always write to an output header

    @classmethod
    def read(cls, pdr_object, extension, metadata_map):
        """
        Read the metadata of a file pdr has opened:
            - FITS header(s) if the data is FITS
            - PDS4 label if it has one (PDR would have found it)
        """
        label = None
        label_namespaces = None
        #TODO: this is optimized for PDS4 labels right now. it won't work for
        # PDS3 labels which are not XML. Can't use PDR metadata object bc no
        # deep copy
        if pdr_object.metadata.standard == "PDS4":
            # it's possible an input filename is actually the label path,
            # which would work for PDR, so we have to check if it is the label
            # path or the data path. this doesn't work right now if they use
            # the label path and there are multiple files described by the
            # label and the desired data path is NOT the first file in the
            # label.
            label_path = Path(pdr_object.labelname)
            label, label_namespaces = check_label(label_path)
            metadata_path = label_path
            file_name = label.find(".//pds:File/pds:file_name",
                                   label_namespaces)
            data_path = None
            if file_name is not None:
                data_path = label_path.parent / file_name.text
        else:
            metadata_path = Path(pdr_object.filename)
            data_path = metadata_path

        # read any FITS files headers with astropy. the metadata object from
        # PDR varies depending on if there is a label or not present when it's
        # a FITS file. a file astropy can't open as FITS (it finds no SIMPLE
        # card) has no header to read.
        header = None
        primary_header = None
        if data_path is not None:
            try:
                header, primary_header = read_fits_headers(
                    data_path, pdr_object, extension, label is not None
                )
            except OSError:
                pass
        return cls(header, label, label_namespaces, metadata_map,
                   metadata_path, primary_header)

    def get(self, name, required=True):
        """
        Try to get a metadata value in the following order:
            1. from the header, header will be not empty if it is a FITS file.
                if an extension was given, this is the extension's header.
            2. from the primary header, will be not empty if it's a FITS file
                & an extension was given
            3. from the label

        Raises a MetadataError when no metadata value is found.
        """
        self.check_name(name)
        value = self.get_header_value(name, self.header)
        if value is None and self.primary_header is not None:
            value = self.get_header_value(name, self.primary_header)
        if value is None:
            value = self.get_label_value(name)
        if value is None and required:
            raise MetadataError(
                f"Could not find '{name}' in the metadata of "
                f"{self.metadata_path}. Looked for {self.metadata_map[name]})."
            )
        return value

    def set(self, name, value):
        """
        Set metadata value, currently only in FITS headers, using metadata map
        keyword.
        """
        self.check_name(name)
        keyword = self.metadata_map[name].get(FITS)
        if keyword is None:
            raise MetadataError(
                f"'{name}' has no FITS keyword in the metadata map."
            )
        value = self.check_type(name, value)
        self.header[keyword] = value

    def check_name(self, name):
        """
        Every fact has to be in the metadata map, so a misspelled name fails
        right away instead of quietly reading or setting nothing.
        """
        if name not in self.metadata_map:
            raise MetadataError(
                f"'{name}' isn't in the metadata map. Add it to the map "
                f"before using it."
            )

    def get_header_value(self, name, header):
        """
        Get metadata value from header.
        Use header key from metadata map file.
        """
        keyword = self.metadata_map[name].get(FITS)
        if keyword is None:
            return None
        value = header.get(keyword)
        if value is None:
            return None
        value_type = self.map_type(name)
        return value_type(value)

    def get_label_value(self, name):
        """
        Get metadata value from label. Use label key from metadata map file.
        Look for it anywhere in the label, like metaget from PDR.
        If there's more than one match, give a warning.
        """
        path = self.metadata_map[name].get(PDS)
        if self.label is None or path is None:
            return None
        # ElementTree needs a prefix on every part, so add pds: where there
        # isn't one
        parts = []
        for part in path.split("/"):
            if ":" in part:
                parts.append(part)
            else:
                parts.append(f"{PDS}:{part}")

        # .// means don't look just at first level of label
        matches = self.label.findall(".//" + "/".join(parts),
                                     self.label_namespaces)
        if len(matches) == 0:
            return None
        if len(matches) > 1:
            warnings.warn(
                f"'{path}' is in the label {len(matches)} times, we will use "
                f"the first one."
            )
        element = matches[0]
        if element.text is None:
            return None
        # label values are text, convert them to the type the map gives
        value_type = self.map_type(name)
        return value_type(element.text)

    def check_type(self, name, value):
        """
        Check a value being set matches what we expect in the given metadata
        map.
        """
        expected = self.map_type(name)
        if expected is float and isinstance(value, int):
            return float(value)
        if not isinstance(value, expected):
            raise MetadataError(
                f"'{name}' must be {expected.__name__} (from the metadata "
                f"map), got {value!r}."
            )
        return value

    def map_type(self, name):
        return METADATA_TYPES[self.metadata_map[name].get("type", "str")]


def check_metadata_map(metadata_map):
    """
    Check metadata YAML for validity. Collect problems for logging in
    PipelineConfig.
    """
    problems = []
    for name, entry in metadata_map.items():
        if not isinstance(entry, dict):
            problems.append(
                f"{name}: must be a mapping with a type, with a FITS and "
                f"or pds keyword."
            )
            continue
        type_name = entry.get("type", "str")
        if type_name not in METADATA_TYPES:
            problems.append(
                f"{name}: type must be one of {list(METADATA_TYPES)}, "
                f"not {type_name}."
            )
    return problems


def read_fits_headers(filepath, pdr_object, extension, labelled):
    """
    Read in the FITS headers of a FITS file. Return primary header, and if
    there are multiple HDUs and an extension was indicated, return that header
    as well.
    """
    with fits.open(filepath) as hdus:
        hdu_index = 0
        if extension is not None and len(hdus) > 1:
            names = list(pdr_object.keys())
            if not labelled and extension in names:
                hdu_index = names.index(extension)
            else:
                warnings.warn(
                    f"We couldn't tell which HDU of {filepath.name} "
                    f"'{extension}' is from, so metadata was only read from "
                    f"the primary header."
                )
        header = hdus[hdu_index].header.copy()
        primary_header = None
        if hdu_index != 0:
            primary_header = hdus[0].header.copy()
    return header, primary_header


def check_label(label_path):
    """
    Read in a PDS label. Not using PDR so we can copy the metadata over to
    output DataModels.
    """
    namespaces = {}
    for event, (prefix, uri) in ET.iterparse(label_path,
                                             events=["start-ns"]):
        if prefix == "":
            prefix = PDS
        namespaces[prefix] = uri
    return ET.parse(label_path).getroot(), namespaces


def make_fits_header(metadata):
    """
    Make a new FITS header with inherited metadata and updates from the step.
    """
    header = metadata.header.copy()

    for name, entry in metadata.metadata_map.items():
        keyword = entry.get(FITS)
        if keyword is None or keyword in header:
            continue
        # check primary header and then label for the metadata value. use
        # the primary header value unless it only exists in the other header.
        value = metadata.get(name, required=False)
        if value is not None:
            header[keyword] = value

    header["DATE"] = datetime.now(timezone.utc).isoformat(timespec="seconds")

    # software alt key option or configur or program
    header["CREATOR"] = f"vermeer v{__version__}"

    # history tracks steps that have altered the output and the input it
    # inherited its metadata from. the history was set in Step run.
    for entry in metadata.history:
        header.add_history(f"{entry['step_id']} ({entry['step']})")
    return header