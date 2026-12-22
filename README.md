# vermeer
Framework for defining and running calibration pipelines for images.

### Running via the CLI

#### List Possible Processing Steps
`vermeer list_steps`: List all available steps with a brief description for each.

```console
$ vermeer list_steps
bias_subtraction    Remove the offset (bias) from an ImageModel via a bias frame or value.
decompress_z9       Decompress an HE* NEF file into an ImageModel and a metadata text file.
exposure_time       Divide data by the exposure time.
flat_field          Flat field an image using a pre-existing flat field.
linearity_lut       Basic correction for image non-linearity using a lookup table (LUT).
```
#### Describe a Processing Step's Requirements 
`vermeer describe STEP_NAME`: Describe a given step, including its inputs, parameters, and outputs.

```console
$ vermeer describe flat_field

Flat field an image using a pre-existing flat field.

Inputs:
  image:
    model_type: ImageModel
    required? required
    hardware default: None
    dimensions: (2, 3)
  flat:
    model_type: ImageModel
    required? required
    hardware default: flat_field
    dimensions: (2, 3)

Outputs:
  image: ImageModel

Params:
  flat_op:
    dtype: str
    required? required
    default: None
    hardware default: flat_op
    options: ('multiply', 'divide')
```

#### Validate a Pipeline Configuration File 
`vermeer validate CONFIG_FILE`: Checks the given configuration file against the schema, pipeline version, calibration step inputs, outputs, and parameters for validity. 
  - If there are problems, writes a `*_problems.yml` file next to the input config file. 
  - Otherwise, writes the evaluated `PipelineConfig` as `*_validated.yml` how it would run.

If there are issues, `validate` will alert you to them:

```console
$ vermeer validate -v z9_test.yml

Problems were found in z9_test.yml.
A problem report was written to: /home/scientist/vermeer/testing/z9_test_problems.yml

run_ID: 20261222T143246Z
config_file: /home/scientist/vermeer/testing/z9_test.yml
pipeline_version: 0.0.0
problems:
  calibration_steps:
    flat1:
      inputs:
        image:
        - File out_linear.fits doesn't exist. Check spelling, directories, or previous
          step output paths.
      params:
        flat_op:
        - flatoperation is not a valid key in the hardware file.
```
Otherwise, it confirms the configuration file will likely run successfully: 
```console
$ vermeer validate -v z9_test.yml

z9_test.yml is valid, as far as we can tell without running the pipeline.
The evaluated config was written to: /home/scientist/vermeer/testing/z9_test_validated.yml
```

#### Run a Pipeline from a Configuration File 
`vermeer run CONFIG_FILE`: Runs the same process as `validate` and, if there are no problems, runs the pipeline. The finalized `PipelineConfig` is written as it ran to the run output folder.

where a `CONFIG_FILE` is a YML file modeled after the chosen config schema (see `config_schema` folder)

```console
$ vermeer run -v z9_test.yml
Making run dir: output/art002e029783_r20261222T144530Z.
Running nef_he_decomp, decompress_z9.
Running linearity, linearity_lut.
Running labflat, flat_field.
Running exposure_correction, exposure_time.
Cleaning up unwanted outputs.
Writing the config, as it ran, to output/art002e029783_r20261222T144530Z/z9_test_20261222T144530Z.yml.
```
The output configuration file in the run folder (`/z9_test_20261222T144530Z.yml` above) contains a run log section
for each calibration step. See example below. 
```yaml
- step_id: exposure_correction
  step: exposure_time
  params:
    exptime: 6.0
  inputs:
    image: out_flat1.fits
  outputs:
    image: art002e029783_calibrated.fits
  retain:
    image: true
  browse: {}
  run_log:
    status: COMPLETED
    start_time: '2026-12-22T22:45:33.313412+00:00'
    stop_time: '2026-12-22T22:45:34.448216+00:00'
    warnings: []
    errors: []
```

#### Bulk Run Mode & Verbosity 
Extras: 
- `-v`, `--verbose`: Prints what the pipeline is doing to the terminal. 
-  `-b TABLE`, `--bulk TABLE`: Bulk mode where CONFIG_FILE is a template and TABLE is a CSV, one run per row. 

### Formatting the Configuration File

Required:
- `pipeline_software_version`: this version of vermeer
- `schema_version`: a config schema version
- `calibration_directory`: an existing folder
- `default_input_directory`: an existing folder
- `default_output_directory`: an existing folder
- `calibration_steps`: a list of steps to run, described further below.

Optional:
- `hardware_id`: a hardware code referencing a hardware file in `vermeer/hardware/` like `{hardware_id}.yml`. Stores default hardware values. 
- `metadata_id`: a metadata code referencing a metadata mapping in  `vermeer/metadata/` like `{metadata_id}.yml`
- `observation_id`: any string. If given, used for making a folder in the output directory called `observation_id`. Any subsequent runs of the same `observation_id` and output directory will save their run folders in that folder. 
- `output_prefix`: Any string, added to output filenames and the output run folder.
- `retain_on_failure`: `true` or `false` (default `false`). If files that were written should be deleted upon successful pipeline completion. 
- `optimize_memory`: `true` or `false` (default `false`). If inputs or outputs will be used again in the pipeline, keep them in memory when `false`. 

#### Bulk Template Formatting
Column names in the input bulk table should correspond to placeholder words in the configuration file template. 
- placeholder: `"${image}"`
- placeholder and extension: `"${image}[SCI]"`

Where _image_ will need to be a column name in the given bulk run table. Each row of that table constitutes a run. 

### Writing a Step in the Configuration File 
```yaml
# Example list of calibration steps. They will run in the order written.
calibration_steps:
  - step_id: flat1
    step: flat_field
    inputs:
      image: frame.fits[SCI]
    params:
      flat_op: HARDWARE[flat_op]
    outputs:
      image: flat1.fits
    retain:
      image: true
```

- `step` (required): a processing step name from `vermeer list_steps`
- `step_id`: a unique string (default `step_{n}`). Useful for differentiating when the same `step` is run multiple times.
- `retain`: `{output_name: true or false}`. If the written file should be kept after a successful pipeline run.  

**Input Options**
- file name: `frame.fits`
- file name and extension: `frame.fits[SCI]`
- PDS label and data file: `obs.xml[obs.tif]` or `obs.tif[obs.tif]`
- hardware key: `HARDWARE[flat_2026b]`, must be a real key in the hardware file at `hardware/{hardware_id}.yml`
- If not filled in: uses the step's hardware default, if it has one. For example, the flat_field step looks for a `HARDWARE[flat_field]` value.

**Param Options**
- value of the param's data type: `3.4`
- hardware key: `HARDWARE[flat_op]`
- metadata reference: `{input: image, key: exposure_time}`. The key must match a key in the metadata file at `metadata/{metadata_id}.yml`
- If not filled in: uses the hardware default, then the step default if available

**Output Options**
- file name, not a previous output or input: a FITS file (like `flat1.fits`) for an image, a parquet file for a table.
- if not given, uses a default 
- FITS outputs have only one HDU. 
- FITS outputs have metadata written to their headers. 

### Oddities
- `None` is not a valid Param value. 
- PyYAML treats values that begin with zero as octal, so an obs_id or any other value in the config file that starts with zero will not be read as intended. You could put a value in quotes in the YAML when there is a zero at the start, like for an observation ID. 
- At the moment, a required metadata value can't be a bool. We can add a check for this explicitly looking for true in the string that is expected to hold a bool. 
- 1e3 is read as a string, YAML needs 1.0e+3.
- Right now, we are not writing new PDS labels. Only metadata being written is in FITS headers.

```mermaid
---
config:
  theme: dark
  themeVariables:
  fontSize: 5px
  flowchart:
    nodeSpacing: 5
    rankSpacing: 20
    padding: 6
---
flowchart TD
    cli["cli.py main()<br/>vermeer [command] config.yml"]
    subgraph orch["orchestrator.py &nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp"]
        pc["PipelineConfig(config_file)<br/> - reads input config file, schema, hardware<br/> - builds steps as they will run"]
        choice{"command: validate or run?"}
        rp["run_pipeline()<br/>each step: step.run() → process()"]
        cu["clean_up()<br/>delete written files not marked for retention"]
        rep["write {run_ID}_config.yml<br/>in run folder, with run logs"]
        problems["ConfigError<br/>writes {run_ID}_problems.yml<br/>next to the config file, then stops"]
        val["write {run_ID}_config.yml<br/>to default_output_directory, then stops"]
        fail["a step fails:<br/>steps using its outputs are skipped and errors are logged"]
    end

    cli --> pc
    pc -- problems --> problems
    pc -- ok --> choice
    choice -- validate only--> val
    choice -- run pipeline --> rp --> cu --> rep
    rp <-- issue arises during run --> fail
```