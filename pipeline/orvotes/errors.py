class StageError(Exception):
    """A stage failed in a way the CLI reports with a specific exit code."""

    def __init__(self, exit_code: int, message: str) -> None:
        # Both arguments go to Exception so that a worker process can send the error back.
        super().__init__(exit_code, message)
        self.exit_code = exit_code
        self.message = message

    def __str__(self) -> str:
        return self.message
