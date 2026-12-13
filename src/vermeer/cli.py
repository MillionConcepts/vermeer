import argparse
import sys
from pathlib import Path

from .orchestrator import execute_pipeline
from .bulk_proc import execute_bulk
from .step import Step


def main(argv=None):
    parser = argparse.ArgumentParser(prog="vermeer")
    commands = parser.add_subparsers(dest="command", required=True)

    # validate and run both share config_file and verbose
    config_args = argparse.ArgumentParser(add_help=False)
    config_args.add_argument("config_file", type=Path)

    config_args.add_argument(
        "-v", "--verbose",
        action="store_true",
        help="Pipeline is more talkative while running.",
    )

    config_args.add_argument(
        "-b","--bulk",
        type=Path,
        metavar="BULK_TABLE",
        help="For bulk processing runs, where the config file is a template "
             "filled in with values from the BULK_TABLE.",
    )

    commands.add_parser(
        "run",
        parents=[config_args],
        help="Checks a given config file, then runs the pipeline if "
             "there are no known errors."
    )

    commands.add_parser(
        "validate",
        parents=[config_args],
        help="Checks a given config file, writes it as it will run if there "
             "are no problems."
    )

    commands.add_parser(
        "list_steps",
        help="Lists all possible processing steps."
    )

    describe_parser = commands.add_parser(
        "describe",
        help="Describes a given step, including its inputs, outputs, and "
             "params."
    )
    describe_parser.add_argument("step_name")

    args = parser.parse_args(argv)

    if args.command == "list_steps":
        for name, step_class in sorted(Step.all_steps.items()):
            #TODO: this uses the first line of the docstring as a description.
            # so we should standardize using brief, descriptive one liners
            # for each step subclass. or decide another way to format this.
            summary = (step_class.__doc__ or "").strip().split("\n")[0]
            # pad the name so they line up nicely
            print(f"{name:20}{summary}")
        return 0

    if args.command == "describe":
        step_class = Step.all_steps.get(args.step_name)
        if step_class is None:
            print(f"There is no processing step called '{args.step_name}'. "
                  f"Run 'vermeer list_steps' to list all steps.")
            return 1
        print(step_class.describe())
        return 0

    if args.bulk:
        return execute_bulk(
            args.command,
            args.config_file.resolve(),
            args.bulk.resolve(),
            verbose=args.verbose
        )

    # resolved once here, so everything after has the full path
    return execute_pipeline(
        args.command,
        args.config_file.resolve(),
        verbose=args.verbose
    )

if __name__ == "__main__":
    sys.exit(main())