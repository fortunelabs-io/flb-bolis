"""The Bolis host package.

Holds the CLI, the flasher, the control line codec, the control line
transport, and the sweep plan.
"""

import contextlib
from collections.abc import Iterator
from importlib.metadata import version

__version__ = version("bolis")


class BolisError(Exception):
    """The base class of every exception that the Bolis host package raises.

    The CLI prints the four parts of an error in the order below. The text of
    the exception holds the message and the detail, because a run record that
    states why a run stopped needs no advice.

    Attributes:
        message: What failed, in whole sentences.
        outcome: What Bolis did with the data, or the empty text.
        action: What the user can do, or the empty text. It can hold more than
            one line.
        detail: What the system or a node reported, in whole sentences, or the
            empty text.
    """

    def __init__(
        self, message: str, *, outcome: str = "", action: str = "", detail: str = ""
    ) -> None:
        """Holds the four parts of the error.

        Args:
            message: What failed.
            outcome: What Bolis did with the data.
            action: What the user can do.
            detail: What the system or a node reported.
        """
        super().__init__(f"{message} {detail}" if detail else message)
        self.message = message
        self.outcome = outcome
        self.action = action
        self.detail = detail


@contextlib.contextmanager
def advise(action: str, outcome: str = "") -> Iterator[None]:
    """Completes a Bolis error that leaves the block without advice.

    A module that raises an error often cannot know which command runs, so the
    caller adds the part that depends on it.

    Args:
        action: What the user can do, for an error that states no action.
        outcome: What Bolis did with the data, for an error that states none.

    Yields:
        Nothing.
    """
    try:
        yield
    except BolisError as error:
        error.action = error.action or action
        error.outcome = error.outcome or outcome
        raise
