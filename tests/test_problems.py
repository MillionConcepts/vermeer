import pytest
import yaml

import vermeer
import vermeer.steps
from vermeer.errors import ConfigError
from vermeer.pipeline_config import PipelineConfig


def test_bad_config_gives_problems(tmp_path):
    """
    Check several purposeful problems in a config file become 'problems' when
    the PipeLineConfig class is instantiated.
    """
    config_path = tmp_path / "config.yml"
    config_path.write_text(
f"""pipeline_software_version: "{vermeer.__version__}"
schema_version: "0.0.0"
calibration_directory: {tmp_path}
default_input_directory: {tmp_path}
default_output_directory: {tmp_path}
calibration_steps:
  - step_id: fake_step_id
    step: fake_step
  - step_id: invalid_exp_time_val
    step: exposure_time
    inputs:
      image: missing.fits
    params:
      exptime: 2
  - step_id: flatfield
    step: flat_field
    inputs:
      image: missing.fits
      flat: hardware[flatfieldname]
    outputs:
      flat_op: multiply
    params:
      exptime: 2"""
)

    with pytest.raises(ConfigError) as error:
        PipelineConfig(config_path)

    problems = yaml.safe_load(str(error.value))["problems"]
    steps = problems["calibration_steps"]
    # fake_step is not a real calibration step
    assert "step" in steps["fake_step_id"]
    # input image doesn't exist
    assert "image" in steps["invalid_exp_time_val"]["inputs"]
    # should be a float exptime value
    assert "exptime" in steps["invalid_exp_time_val"]["params"]
    # flatfieldname not a valid hardware key
    assert "flat" in steps["flatfield"]["inputs"]
    # flat_op is a param name not an output for flat field
    assert "flat_op" in steps["flatfield"]["outputs"]
