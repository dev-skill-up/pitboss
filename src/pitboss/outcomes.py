"""What an action gives back: written, reported, refused, or failed."""

import dataclasses
from collections.abc import Callable

from .kinds import Action as Verb


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Done:
    """The action wrote.

    Attributes:
        do: the action.
    """

    do: Verb


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Reported:
    """The brief of the state, written nowhere.

    Attributes:
        brief: the brief.
    """

    brief: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Refused:
    """The action was not run, and nothing was written.

    Attributes:
        do: the action.
        why: what did not belong, or what the edge could not show.
    """

    do: Verb
    why: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Failed:
    """The action ran and the program it called failed.

    Attributes:
        do: the action.
        status: the program's exit status.
        message: what the program said, as it said it.
    """

    do: Verb
    status: int
    message: str


class Refusal(Exception):
    """The edge refuses a write it cannot show is safe."""


class Failure(Exception):
    """A program the edge called exited non-zero.

    An exception cannot be a frozen dataclass (raising one sets its traceback), so
    the data is its two arguments, made by ``of`` and read by the properties.
    """

    @classmethod
    def of(cls, *, status: int, message: str) -> "Failure":
        """Make the failure of a program.

        Args:
            status: its exit status.
            message: what it said on standard error.

        Returns:
            The failure.
        """
        return cls(status, message)

    @property
    def status(self) -> int:
        """Its exit status.

        Returns:
            The status.
        """
        return int(self.args[0])

    @property
    def message(self) -> str:
        """What it said on standard error.

        Returns:
            The message.
        """
        return str(self.args[1])


Outcome = Done | Reported | Refused | Failed


def settled(do: Verb, act: Callable[[], Outcome]) -> Outcome:
    """Run an action, and say a refusal or a failure of its write as its outcome.

    The one place a raised write becomes a result: the actions hold no conditional.

    Args:
        do: the action.
        act: the action, run with no arguments.

    Returns:
        What it gave, ``Refused`` for a refusal of the edge, ``Failed`` for a program
        that failed.
    """
    try:
        return act()
    except Refusal as refusal:
        return Refused(do=do, why=str(refusal))
    except Failure as failure:
        return Failed(do=do, status=failure.status, message=failure.message)
