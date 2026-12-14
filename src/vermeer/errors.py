
class PipelineError(Exception):
    """For errors during pipeline run."""

class MetadataError(Exception):
    """For errors re: finding or writing metadata."""

class ConfigError(Exception):
    """For errors in run config file."""
    def __init__(self, message, run_ID=None, problems=None):
        super().__init__(message)
        self.run_ID = run_ID
        self.problems = problems
