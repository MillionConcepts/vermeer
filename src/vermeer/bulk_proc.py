"""
For running bulk mode: validate or run the pipeline multiple times.
The config file is treated as a template. The user provides a table
file where the columns fill in the template.

Each config file variant is written, then run.
"""

import csv
from pathlib import Path
from string import Template

from .orchestrator import execute_pipeline

def execute_bulk(
    run_type,
    config_template_path: Path,
    config_table_path: Path,
    verbose: bool = False,
):
    """
    Run validate or the whole pipeline on a bulk set of observations,
    filling in a given config template with values from a table.

    Run observations in order in the table, one at a time.
    """

    # load config file as a Template and load the values to fill it with
    config_template = Template(config_template_path.read_text())
    try:
        if config_table_path.suffix == ".csv":
            # using csv avoids pandas doing weird things with types. like if
            # there's a 0 in front of a string of numbers etc.
            with config_table_path.open(newline="") as f:
                config_vals = list(csv.DictReader(f))
        else:
            raise ValueError("Input bulk run values must be in a .csv file.")
        if len(config_vals) == 0:
            print(f"Config table, {config_table_path}, is empty.")
            return 1
    except Exception as e:
        print(f"Error reading bulk run values table, "
              f"{config_table_path}. Error: {e}")
        return 1

    template_placeholders = config_template.get_identifiers()
    table_cols = config_vals[0].keys()
    missing_placeholders = [name for name in template_placeholders
                            if name not in table_cols]
    if missing_placeholders:
        print(f"{config_template_path} has placeholders with no "
              f"matching column in {config_table_path}: "
              f"{missing_placeholders}")
        return 1

    # run or validate each observation in the loaded config table, track those
    # that fail
    failed_obs = []

    for num, row in enumerate(config_vals, start=1):
        # write filled in template for each obs to its own config file.
        # right now each one is named by its position in the given bulk table.
        config_file = (config_template_path.parent /
                       f"{config_template_path.stem}_row{num}.yml")
        if verbose:
            print(f"Writing config file for obs {num}: {config_file}")
        config_file.write_text(config_template.substitute(row))

        try:
            exit_code = execute_pipeline(
                run_type=run_type,
                config_file=config_file,
                verbose=verbose,
            )
        except Exception as e:
            if verbose:
                print(f"Row {num} did not run correctly, error: {e}")
            exit_code = 1

        if exit_code != 0:
            failed_obs.append(num)

    if verbose:
        print(f"Bulk run complete. Individual run config files are written in "
              f"{config_template_path.parent}.")

    if failed_obs:
        if verbose:
            if run_type == "validate":
                print(f"There were issues with the bulk run."
                      f" The following rows did not pass: {failed_obs}. "
                      f"See the output *problems.yml files. ")
            else:
                print(f"There were issues with the bulk run."
                      f" The following rows failed: {failed_obs}.")
        return 1

    return 0
