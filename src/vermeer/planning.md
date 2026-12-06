## Planning 

*Not everything is currently implemented as written.*

### file / data tracking 

| where | key | value | uniqueness | when |
|---|---|---|---|---|
| `pipeline_config.manifest` | path | `DataRef` | one per file| Config validation|
| `step.input_refs` | input name | `(DataRef, extension)` | one per step's input| Config validation|
| `step.output_refs` | output name | `DataRef` | one per step's output | Config validation |
| `data` in `run_pipeline` | `(DataRef, extension)` | `DataModel` | one per piece of data in memory | Pipeline runtime|
| `MetadataRef`, a param value | NA | `(input name, metadata key)` | one per step's param that is a metadata value | Config validation is when MetadataRef is made, value looked up at Pipeline runtime|

### classes

**Class Step (this is based on JWST STPIPE)**

Base class for a processing step.

- Attributes:
  - Step ID (unique name for each instance of a step in the pipeline)
    - Ex: lab flat and observation flat application would be two separate steps with unique step IDs
  - Inputs
  - Outputs
  - Parameters
- We write a subclass for each type of processing step (ie flat fielding, bias subtraction etc).
- Each subclass has a “process” function used to run the step.

**Class Param**

Each parameter in a Step subclass is written as a Param object.

We use the attributes of each Param to check against what is written in the given config file

- Attributes:
  - Type (str etc)
  - Options (if function accepts limited number of values for this parameter)
    - `'flat_op': Param(str, options=("multiply", "divide"))`
  - Is_file: if we expect this to be a filepath. IDK if we want to keep this option because idk if we want to allow params to be filepaths.
  - Required: require param to run step process?
  - Default: default value

Logic for loading params: 
1. if config file gives a param value & it is valid -> use it 
  a. if the value is a value, use it
  b. if it's a path / key combo, check the input exists as a DataRef or make the DataRef 
2. if a param isn't in the config file and isn't required, skip 
3. if it's required and there is a hardware_default key that has a match in the hardware file, use it 
4. if it's required and there's a default in param_default, use that 

**Class DataRef**

Class for holding information about input or output files used / produced by the pipeline.

Doesn't hold the data itself, but is a reference for writing it, keeping it in memory, paths, etc.

One DataRef instance for a file, NOT for each usage of a file

- Attributes:
  - Path: where it's stored or where to write it
  - made_by : step that outputs this, None if pre-made
  - .used_by = []: every step that takes this as input
  - write: write after making?
  - retain: keep on disk after pipeline run or not

Should there be a subclass for each used key within a file? Since PDR often loads multiple data objects and not all of them may be used by the pipeline. And each Step subclass won’t know exactly what key to use.

**Class PipelineConfig**

Class for configuration of a run, built from a config YML file.

As part of building out a PipelineConfig instance (one instance per run), we identify problems in the given config yml and flesh out missing parts, like output file names if not given by the user.

- Attributes (not all of them):
  - Run_ID: unique value for each run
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
  - No fallback to outputs from a previous step.
  - Perhaps have defaults be findable in the hardware file? For things like flat field etc. Or be able to reference a key in the hardware file instead of filepath?
    - Like: hardware[‘flatfield’] etc
- No inputs can be given NOT listed by the step class.
- Input files must already exist OR will exist by the time a step is run. They can be in memory (will be pulled from data dict) or written if a product of a previous step.
- Files are looked for in:
  - Output directory (for output from an earlier step)
  - Default input directory, calibration directory
- Can specify just a filename, in which case the primary HDU or the data object will be loaded
- Or can specify a filename or a filename and a specific data object/extension (keys in PDR)
  - For example, for pulling a mask from a PDR metadata object: you would need to specify file: {filename}, extension:{metadata}
- Filename always required
- Extension must be valid and real

**Output File Rules:**

- No outputs can be given NOT listed by the step class.
- If output paths are not specified, defaults are used:
  - Default output file paths:
    - If the user provides prefix in the config file:
      - `{prefix}_{step_id}_{output}.fits`
    - Else:
      - `{step_id}_{output}.fits`
- Or the user can specify an output file path:
  - It can be relative or absolute
    - Might want to get rid of absolute to keep everything in the run folder?
  - No automatic extension, it’s 1:1 file:output data if the given output path is unique for that step
- Multiple outputs from the same step CAN have the same output path if it’s a FITS file (our default).
  - They must have unique extensions. These can be assigned or default to the outputs name in upper case (like IMAGE or MASK).
- Acceptable output path scenarios:
  - Not used as an output path anywhere else in the pipeline
  - Used as an output path in the same step by another object which will be saved under a different extension. These will be written together into one file.
- A given output path must not:
  - Be an output of a different step (overwrite situation)
  - Be read as an input for a previous step or the current step (overwrite danger situation, although the folders may be different).
  - Output of the same step with the same extension
- At the moment, write and retain should match for any outputs written to the same file. This might make sense to change.

### memory vs write to disk etc

Setting per output file (each a DataRef object):

| Write | Retain | On disk? | In memory? |
|---|---|---|---|
| true | true | Kept after pipeline run | Until last used as an input by a step |
| true | false | Deleted at end of pipeline run | Until last used as an input by a step |
| false | NA / ignored | Not written | Until last used as an input by a step OR removed from memory immediately if no later step uses it |

Possible optimize_memory setting for whole pipeline:
|  | Optimize_memory: false (default) | Optimize_memory: true |
|---|---|---|
| Outputs a later step have as an input| Stays in memory, written to disk when write = True | Written to disk and read back in later |
| Existing input files (not output of a previous step) | Read in once, stays in memory until last use | Read in by each step that uses it, removed from memory after each use |
| Most memory usage? | Probably midway through a pipeline when a lot of inputs / outputs are still going to be used later | Whatever singular step has the largest inputs and outputs |
| Speed implications | faster | Slower because more reading |
