## overview 

**running via CLI** 
- Only validate:`vermeer validate [config_file]`
  - Builds a PipelineConfig instance from input config file, filling in defaults and building out paths. 
  - If there are huge problems (like wrong software version indicated), problems are returned early. Problems include: 
    - wrong schema version
    - config file not readable
    - wrong software version
  - Otherwise, any other problems with the config are output in a problem YML file formatted like a config file ({config_stem}_problems.yml). A run cannot proceed while there are problems with the PipelineConfig. 
  - If there are no problems, the evaluated PipelineConfig is written to a YML file, {config_stem}_validated.yml. A validated YML file is only written  when `validate` is called. 
  - `validate` would be kind of silly to run on a bulk processing run. Makes more sense to run on one or two example observations, and then if there are no problems the given config will probably work across all observations in a bulk run.
- A full run: `vermeer run [config_file]`
  - If the PipelineConfig instance is made with no problems arising, we run the pipeline. If there are problems, it stops before running and gives the problems report. 
  - Make unique run dir at this point (if PipelineConfig has problems we don't want to make a bunch of unique run dirs that never get used again.)
  - Run the pipeline by running each step: read in inputs, evaluate any metadata params, write outputs, keep outputs used later in memory if optimize_memory = False.
  - After run_pipeline, the config file as used is written to a YML. metadata params that were evaluated use their actual value instead of acting as a pointer. written to: {config_file.stem}_{pipeline_config.run_ID}.yml

additional option: make the run verbose with `-v` or `--verbose`, the run will print overviews of what it's doing.  


### file / data tracking 

| where | key | value | uniqueness | when |
|---|---|---|---|---|
| `pipeline_config.manifest` | path | `DataRef` | one per file| Config validation|
| `step.input_refs` | input name | `(DataRef, extension)` | one per step's input| Config validation|
| `step.output_refs` | output name | `DataRef` | one per step's output | Config validation |
| `data` in `run_pipeline` | `(DataRef, extension)` | `DataModel` | one per piece of data in memory | Pipeline runtime|
| `MetadataRef`, a param value that can be kept in step.param_vals| NA | `(input name, metadata key)` | one per step's param that is a metadata value | Config validation is when MetadataRef is made, value looked up at Pipeline runtime|

### classes

**Class Step (this is based on JWST STPIPE)**

Base class for a processing step.

- Attributes:
  - Step ID (unique name for each instance of a step in the pipeline)
    - Ex: lab flat and observation flat application would be two separate steps with unique step IDs
  - Step name (step_name), which comes from each subclass name, FlatField = flat_field. flat_field is what you would use to indicate the step you want to run in the config file.
  - Inputs
  - Outputs
  - Parameters
- We write a subclass for each type of processing step (ie flat fielding, bias subtraction etc).
- The orchestrator calls the Step method `run` which fills in metadata params, will check inputs and outputs, and then calls `process`, the unique application of a processing step in each Step subclass. 

**Class Param**

Each parameter in a Step subclass is written as a Param object.

We use the attributes of each Param to check against what is written in the given config file

- Attributes:
  - Type (dtype): str etc 
  - Options (if function accepts limited number of values for this parameter)
    - `'flat_op': Param(str, options=("multiply", "divide"))`
  - Required: require param to run step process?
  - param_default: Define a default for this param in this step
  - hardware_default: if there's a common hardware key that can be used as the param default, if a hardware file exists 
  - constraints: rules a param's value must pass, a (function, description). Description is used for errors. Example would be something like exp_time must be greater than 0. 

Logic for loading params to PipelineConfig: 
1. if config file gives a param value & it is valid -> use it 
  a. if the value is a value, use it
  b. if it's an input / key combo, check the input exists as an input to the step. Make a MetadataRef object. 
2. if a param isn't in the config file and isn't required, skip 
3. if it's required and there is a hardware_default key that has a match in the hardware file, use it 
4. if it's required and there's a default in param_default, use that 
5. Otherwise, if it's required, we have a problem.

**Class DataRef**

Class for holding information about input or output files used / produced by the pipeline.

Doesn't hold the data itself, but is a reference for writing it, keeping it in memory, paths, etc.

One DataRef instance for a file, NOT for each usage of a file

- Attributes:
  - Path: where it's stored or where to write it
  - write: write after making?
  - retain: keep on disk after pipeline run or not
  - made_by : step ID that outputs this, None if pre-made
  - used_by: every step ID that takes this as input
  - data_model: If we expect an ImageModel or TableModel

**Class MetadataRef** 
For holding references to metadata in input files that will be evaluated at run time and then passed as a param to the step.

**Class Input** 
For describing what we expect of step inputs, much like Class Param. 
- Attributes: 
  - model_type: If we expect a file to load as an ImageModel (ndarray) or a TableModel (pd DF)
  - required
  - hardware_default: if a common hardware key points to a filename (like for a flat field etc.)

**Class PipelineConfig**

Class for configuration of a run, built from a config YML file.

As part of building out a PipelineConfig instance (one instance per run), we identify problems in the given config yml and flesh out missing parts, like output file names if not given by the user.

- Attributes (not all of them):
  - Run_ID: unique value for each run
  - hardware: if there's a valid hardware, load it as a dict
  - Config_problems: dict used for tracking problems with the given config file. Dict structure used to organize problems like the config file structure.
  - Anything in the corresponding config schema for the given config file
  - Steps: list of Step class objects, one for each step, in order, to be run by the pipeline
  - Manifest: dict of DataRef objects, one object per file used (input or output) by the pipeline
    - Used for tracking when to write, remove from memory etc each file
    - Used for checking input/output and output/output file name overlaps
    - Used for making sure a required input file will exist by the time it’s needed
    - Keys are paths
    - Doesn’t hold data itself, more like a card catalog system
- We make PipelineConfig before any actual pipeline running, making PipelineConfig is basically most of the “validation” required for a validation / dry run

### input and output file rules

We check config file inputs and given or default file outputs against the rules below when filling out Dataref objects in the manifest.

**Input File Rules:**

- Every input a step class declares must be given in the config file. 
  - unless there's a hardware_default for that Input, and it's in the hardware file  
  - No fallback to outputs from a previous step.
- No inputs can be given NOT listed by the step class.
- Input files must already exist OR will exist by the time a step is run. They can be in memory (will be pulled from data dict) or written if a product of a previous step.
- Files are looked for in: run output folder (earlier outputs, default input dir, cal dir)
- Can specify just a filename, in which case the primary HDU or the data object will be loaded
- Or can specify a filename or a filename and a specific data object/extension (keys in PDR), like 'image.fits[FLAG]' for a flag key in image.fits. There will be an error if your filename has [ ] for some reason. 
- Filename always required

**Output File Rules:**

- No outputs can be given NOT listed by the step class.
- If output paths are not specified, defaults are used:
  - Default output file paths:
    - If the user provides prefix in the config file:
      - `{prefix}_{step_id}_{output}.fits`
    - Else:
      - `{step_id}_{output}.fits`
      - parquet for tables 
- Or the user can specify an output file path:
  - It can be relative or absolute
    - Might want to get rid of absolute to keep everything in the run folder?
  - No automatic extension, it’s 1:1 file:output data if the given output path is unique for that step
- Acceptable output path scenarios:
  - Not used as an output path anywhere else in the pipeline
- A given output path must not:
  - Be an output of a different step (overwrite situation)
  - Be read as an input for a previous step or the current step (overwrite danger situation, although the folders may be different).
  - Output of the same step with the same extension

### memory vs write to disk etc

Setting per output file (each a DataRef object):
Right now write is always True. 
| Write | Retain | On disk? | In memory? |
|---|---|---|---|
| true | true | Kept after pipeline run | Until last used as an input by a step |
| true | false | Deleted at end of pipeline run | Until last used as an input by a step |

optimize_memory setting for whole pipeline:
|  | Optimize_memory: false (default) | Optimize_memory: true |
|---|---|---|
| Outputs a later step have as an input| Stays in memory, written to disk when write = True | Written to disk and read back in later |
| Existing input files (not output of a previous step) | Read in once, stays in memory until last use | Read in by each step that uses it, removed from memory after each use |
| Most memory usage? | Probably midway through a pipeline when a lot of inputs / outputs are still going to be used later | Whatever singular step has the largest inputs and outputs |
| Speed implications | faster | Slower because more reading |

If a step fails and retain_on_failur = True, all written files are kept. Otherwise, only files marked for retention are kept. 

## TO DO: 

  - logging: only for the pipeline run portion or the validation portion too? 
    - put it all in run record yaml 
  - type hints
  - check input and output DataModels 
    - a lot of that will now be handled with errors
      - probably in Step `run`
      - Is it the DataModel type we expect?
      - check dtype compatability? shape compatability? etc 
  - ability to load specific cols or rows from a table? instead of just passing the whole df. Or a way to indicate the relevant col names. 
    - dark correction step using some kind of table: exp time vs exponential dark vals 
  - Writing and passing metadata 
  - assume unit for config unless different unit in metadata etc 
    - how to note when a step changes metadata
    - metadata inheritance? 
    - metadata key defs in hardware default file? but it's not really a hardware thing 
    - writing to a label vs header. PDR objects include label metadata, but I don't think we plant to write labels rn.
    - don't actually write metadata rn, only pass on to objects kept in memory. 
    - units. check / modify units? 
      - Ex: what if exposure time is in ms but we want s 
      - HARDCODE THIS 
  - not require specific filenames for inputs / outputs? allow user to use a random word for piping inputs / outputs and then use default names? DONT DO THIS 
  - step config: for different conda envs, require previous steps to be run, etc 
    - different conda envs: ignore this rn
  - bulk processing mode 
  - hard coding some key names from the config schema in the pipeline / PipelineConfig... unavoidable? 

  - for run id: make time plus random string, check if that folder in outputs exists, if it does,
    make a new one 
  Artemis specific: 
  - implement modules for all steps we think artemis will need