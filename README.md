# vermeer
Framework for defining and running calibration pipelines for images.


**running via CLI** 
- Only validate:`vermeer validate [config_file]`
  - Builds a PipelineConfig instance from input config file, filling in defaults and building out paths. 
  - If there are huge problems (like wrong software version indicated), error is returned early. Problems include: 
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

additional option: make the run verbose with `-v` or `--verbose`, the run will print overviews of what it's doing.  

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
    cli["cli.py main()<br/>vermeer [run_type] config.yml"]
    subgraph orch["orchestrator.py &nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp&nbsp;&nbsp;&nbsp"]
        pc["PipelineConfig(config_file)<br/> - reads input config file, schema, hardware<br/> - builds steps as they will run"]
        choice{"run_type: validate or run?"}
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