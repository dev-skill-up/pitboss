"""What an action gives back: written, reported, refused, or failed."""

import dataclasses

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


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class NotLanded:
    """The action wrote, and GitHub does not show it.

    Attributes:
        do: the action.
        why: what was read back instead.
        exit: the exit status of the command that reports it.
    """

    do: Verb
    why: str
    exit: int = 2


class Unlanded(Exception):
    """The edge wrote, read GitHub back, and the write is not there."""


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


Outcome = Done | Reported | Refused | Failed | NotLanded
