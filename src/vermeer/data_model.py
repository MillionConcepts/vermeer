import numpy as np
import pandas as pd
import pdr
import pyarrow.parquet as parquet
from astropy.io import fits

class DataModel:
    """
    Base class for data passed into and out of each step.

    Used for loading and writing data.

    Most data will be read in via PDR, but some data formats
    may require a custom way to read in the data.
    """

    def __init__(self, data, header=None, metadata=None):
        self.data = data
        self.header = header     # fits header
        self.metadata = metadata # metadata, like .metadata in PDR object

    def read():
        """ Read in file."""
        # use PDR as default
        # check if PDR reads parquet

        # if image, return ImageModel

        # if table, return TableModel

        # otherwise, return data
        return data

    def get_value():
        """ Get value etc from header or metadata."""
        return value


class ImageModel(DataModel):
    """ For images/arraus -> FITs files."""

    def write(self, out_path):
        """ Write images to FITs files."""
        # if output image is inheriting metadata from another
        # image or has it's own metadata, include that


class TableModel(DataModel):
    """ For tables -> Parquet file."""

    def write(selfself, out_path):
        """ Write table to parquet file."""