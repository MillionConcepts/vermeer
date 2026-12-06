from pathlib import Path
import numpy as np
import pandas as pd
import pdr
from astropy.io import fits

from .errors import PipelineError


class DataModel:
    """
    Base class for data passed into and out of each step.

    Used for loading and writing data.

    Most data will be read in via PDR, but some data formats
    may require a custom way to read in the data.

    Attributes:
        data: data values, like an array or table.
        metadata: metadata stored in a dictionary format. data read in by pdr
            will have a pdr metadata format. data read in not via pdr
            will also have metadata stored in a dict, pdr loads header data
            into metadata.
        extension: which object / header of the data was loaded. For cases in
            which a FITS file has multiple extensions or PDR-loaded data has
            multiple objects.
    """

    def __init__(self, data, metadata=None, extension=None):
        self.data = data
        self.metadata = metadata if metadata is not None else {}
        self.extension = extension

    @classmethod
    def read(cls, filepath, extension=None):
        """ Read in file & choose correct data model (table or image)."""
        #TODO: how to check if it's a csv or tab file with a PDS label, in
        # which case PDR can read it?
        filepath = Path(filepath)
        if filepath.suffix in [".csv", ".parquet", ".tab"]:
            return TableModel.read_table(filepath)
        #TODO: this doesn't exist yet and the suffix is made up

        # if filepath.suffix == ".nz9":
        #     return ImageModel.read_nz9format(filepath)

        # if it's not nz9 format, and it's not parquet, assume we can read with
        # PDR until proven otherwise
        return cls.read_with_pdr(filepath, extension)

    @classmethod
    def read_with_pdr(cls, filepath, extension):
        """
        Read in a file with PDR, putting the loaded data in a TableModel or
        ImageModel subclass of DataModel.
        """
        pdr_object = pdr.read(filepath)
        chosen_extension = find_extension(pdr_object, extension)
        data = pdr_object[chosen_extension] # loads the required data
        metadata = pdr_object.metadata
        # pdr returns ndarrays for images and pd DataFrames for tables
        if isinstance(data, np.ndarray):
            return ImageModel(data, metadata, chosen_extension)
        elif isinstance(data, pd.DataFrame):
            return TableModel(data, metadata, chosen_extension)
        raise PipelineError(
            f" {filepath.name}[{chosen_extension}] is a {type(data).__name__}, "
            f"not an ndarray or a pandas DataFrame when loaded by PDR."
        )

    def get_value(self, key):
        """ Get value etc. from header or metadata."""
        #TODO: we can use metaget for metadata that is a PDR Metadata Object,
        # but not all metadata will be a Metadata Object bc not all data can
        # be opened via PDR. all in all, once I know more about how we want
        # to handle metadata, this can be done neater.
        if isinstance(self.metadata, pdr.Metadata):
            # self.extension can be None, not a valid key for MultiDict
            section = self.metadata.get(self.extension, {}) \
                if self.extension else {}
            if key in section:
                value = section[key]
            else:
                # if it's buried in multiple levels of the Metadata Obj,
                # use PDR
                value = self.metadata.metaget(key)
        else:
            # metadata stored in a plain dict
            value = self.metadata.get(key)
        if isinstance(value, dict) and "value" in value:
            # if there's units (PDS3)
            value = value["value"]
        return value

def find_extension(pdr_object, extension=None):
    """
    Extension names don't always make sense relative to the filename
    or object type it is etc.

    We take the user input and reason what the extension is probably
    called in the pdr_object. For example, object ID in a PDS4 label
    may not match the filename nor be something like "Image".

    The idea is: we will let you be specific about extension to prevent
    errors, but if you're not specific, we will try our best to choose
    the right thing, possibly at your peril.
    """
    keys = list(pdr_object.keys())
    # if there is no extension given (None) and one key in the PDR object
    # that isn't 'label', choose that
    if extension is None:
        # this will remove a key called LABELED etc or any other weird key
        # name with LBL, HDR etc in the str. probably not a real issue?
        keys = [
            d for d in keys
            if not any(m in d.upper() for m in ("LABEL", "LBL", "HEADER",
                                                "HDR"))
        ]
        if len(keys) == 1:
            #TODO: give a warning if the only key being returned is a LABEL
            return keys[0] # only one possible value
        for main_data_key in ["IMAGE", "PRIMARY", "DATA", "SCI"]:
        # guess that we want one of these keys if there is more than
        # one key. the order of guessing should maybe change?
            if main_data_key in keys:
                return main_data_key
    # check if given extension is in PDR keys
    if extension in keys:
        return extension
    #TODO: raise error if key doesn't exist, give existing key options
    return None

class ImageModel(DataModel):
    """ For images/arrays -> FITs files."""

    def write(self, filepath):
        """ Write images to FITs files."""
        #TODO: ignoring metadata formatting rn
        #header = fits.Header()
        hdu = fits.PrimaryHDU(self.data)
        # not setting overwrite to True to avoid unexpected collisions
        # (which, ideally, should never happen at this point)
        hdu.writeto(filepath)

    # @classmethod
    # def read_nz9format(cls, filepath):
    #     """
    #     Special function for reading in a Nikon Z9 data format not readable
    #     by PDR.
    #     """
    #     data = np.ndarray
    #     metadata = {}
    #     return cls(data, metadata=metadata)

class TableModel(DataModel):
    """
    For reading tables and writing to parquet files. In the pipeline itself,
    all tables will be pandas DataFrames.
    """

    def write(self, filepath):
        """ Write table to parquet file."""
        #TODO: ignoring metadata writing for tables rn
        self.data.to_parquet(filepath, index=False)

    @classmethod
    def read_table(cls, filepath):
        """
        Read in a parquet, csv, or tab file not openable with PDR (no label).
        """
        if filepath.suffix == ".parquet":
            data = pd.read_parquet(filepath)
        # tables loaded with pandas have .attr which is a form of metadata,
        # and parquet also stores file metadata
        # tables loaded with pyarrow have schema, schema.metadata, and there
        # is also the pyarrow pq.read_metadata which returns a FileMetaData
        # object. really IDK what metadata would be most important for tables.
        # or if we should combine all of those? obviously tables read in via
        # pdr will have their own metadata
        elif filepath.suffix == '.csv':
            data = pd.read_csv(filepath)
        elif filepath.suffix == '.tab':
            data = pd.read_fwf(filepath)
        else:
            #TODO: put an error here if we're supposed to be loading a real
            # table, it probably shouldn't be empty
            data = pd.DataFrame()
        # there is no metadata like in a FITS hdr for csv / tab / parquet,
        # so return empty dict rn
        metadata = {}
        return cls(data, metadata=metadata)
