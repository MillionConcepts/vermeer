
__version__ = "0.0.0"

from pathlib import Path

SCHEMA_DIR = Path(__file__).parent / "config_schema"
HARDWARE_DIR = Path(__file__).parent / "hardware"
METADATA_DIR = Path(__file__).parent / "metadata"

# import to register all the steps with Step
from . import steps
