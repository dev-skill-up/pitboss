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


class Refusal(Exception):
    """The edge refuses a write it cannot show is safe."""


# An exception cannot be frozen: raising one sets its traceback.
@dataclasses.dataclass(kw_only=True, slots=True)
class Failure(Exception):  # noqa: SLD501
    """A program the edge called exited non-zero.

    Attributes:
        status: its exit status.
        message: what it said on standard error.
    """

    status: int
    message: str


Outcome = Done | Reported | Refused | Failed
