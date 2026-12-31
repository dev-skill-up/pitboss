"""What an action gives back: written, reported, refused, or failed."""

import dataclasses
import datetime
import re
from collections.abc import Callable

from .kinds import Action as Verb, Awaited, Do


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Done:
    """The action wrote.

    Attributes:
        do: the action.
    """

    do: Verb


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Waiting:
    """The state waits for an event, and no action is due.

    Attributes:
        on: the event.
        until: how long it may wait.
        brief: the brief of the state, which names what it waits on.
    """

    on: Awaited
    until: datetime.timedelta
    brief: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Nothing:
    """The state is terminal: no action is due, now or later.

    Attributes:
        brief: the brief of the state, which says how the item ended.
    """

    brief: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Refused:
    """The action was not run, and nothing was written.

    Attributes:
        do: what the machine named: an action, or a state that waits or is the owner's.
        why: what did not belong, or what the edge could not show.
    """

    do: Do
    why: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Unpinned:
    """``bats pins-check`` failed: the PR moves more than pins.

    Attributes:
        do: the action.
        said: what the check said.
    """

    do: Do
    said: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Failed:
    """The action ran and the program it called failed.

    Attributes:
        do: the action.
        status: the program's exit status.
        message: what the program said, as it said it.
    """

    do: Do
    status: int
    message: str


class Refusal(Exception):
    """The edge refuses a write it cannot show is safe."""


class Unpinning(Exception):
    """``bats pins-check`` exited non-zero; what it said is the argument."""


class Failure(Exception):
    """A program the edge called exited non-zero.

    An exception cannot be a frozen dataclass (raising one sets its traceback), so
    the data is its three arguments, made by ``of`` and read by the properties.
    """

    @classmethod
    def of(cls, *, status: int, message: str, printed: str = "") -> "Failure":
        """Make the failure of a program.

        Args:
            status: its exit status.
            message: what it said on standard error.
            printed: what it printed on standard output (pitboss#709).

        Returns:
            The failure.
        """
        return cls(status, message, printed)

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

    @property
    def printed(self) -> str:
        """What it printed on standard output.

        Returns:
            The text.
        """
        return str(self.args[2])


Outcome = Done | Waiting | Nothing | Refused | Unpinned | Failed


def by_system(change: Callable[[], object]) -> None:
    """Change the disk, saying a refusal of the system as a failure.

    Args:
        change: the change, run with no arguments.

    Raises:
        Failure: the system refused it; what was changed before stays so.
    """
    try:
        change()
    except OSError as refused:
        raise Failure.of(status=1, message=str(refused)) from refused


# What GitHub says of a PR it could merge now, whose auto-merge it does not enable:
# every required check passed (clean), whatever another one says (unstable).
MERGEABLE_NOW = re.compile(r"Pull request is in (clean|unstable) status")


def unless_mergeable(arm: Callable[[], object]) -> None:
    """Enable a PR's auto-merge, unless GitHub refuses it as mergeable now.

    That refusal says the PR's checks have not begun; the next parse reads whether
    it is armed (keyword: undraft-arms, pitboss#748).

    Args:
        arm: the write, run with no arguments.

    Raises:
        Failure: the write failed for any other reason.
    """
    try:
        arm()
    except Failure as failure:
        if not MERGEABLE_NOW.search(failure.message):
            raise


def settled(do: Do, act: Callable[[], Outcome]) -> Outcome:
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
    except Unpinning as unpinning:
        return Unpinned(do=do, said=str(unpinning))
    except Failure as failure:
        return Failed(do=do, status=failure.status, message=failure.message)
