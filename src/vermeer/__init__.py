
__version__ = "0.0.0"

from pathlib import Path
SCHEMA_DIR = Path(__file__).parent / "config_schema"
#TODO: possibly the hardware folder should move outside the package
HARDWARE_DIR = Path(__file__).parent / "hardware"

# import to register all the steps with Step
from . import steps
