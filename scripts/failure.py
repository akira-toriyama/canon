# The error every command of dongle.py ends with: main() prints it on stderr as
# "dongle.py: <message>" and exits with its status.


class Failure(Exception):
    """A message for stderr and an exit status."""

    def __init__(self, message, status=1):
        super().__init__(message)
        self.status = status
