"""The edge as a test double that records what is written."""

import dataclasses
from collections.abc import Mapping, Sequence
from typing import Protocol

from pitboss import actions, outcomes
from pitboss import states as s
import pitboss.any_state as any_state
from pitboss import handles

HEAD = "a" * 40
Result = tuple[actions.Outcome, Sequence[actions.Write]]


def mergeable(pr: handles.Handle) -> any_state.State:
    """A PR that merges by one call.

    Args:
        pr: the PR.

    Returns:
        The state.
    """
    return s.Mergeable(pr=pr)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Spy:
    """The edge that records each write it is given."""

    _log: list[actions.Write] = dataclasses.field(default_factory=list)

    @property
    def recorded(self) -> Sequence[actions.Write]:
        """The writes, in order.

        Returns:
            The writes.
        """
        return self._log

    def write(self, w: actions.Write) -> None:
        """Record a write.

        Args:
            w: the write.
        """
        self._log.append(w)


class Recording(Protocol):
    """A runner that remembers what it was asked."""

    @property
    def calls(self) -> Sequence[Sequence[str]]:
        """What it was asked, in order.

        Returns:
            The calls.
        """

    def __call__(self, args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of the program.

        Returns:
            The answer.
        """


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Table:
    """A runner that answers from a table and remembers what it was asked.

    Attributes:
        answers: the answer for each path it contains.
        broken: answers every call with text that is not JSON.
    """

    answers: Mapping[str, str] = dataclasses.field(default_factory=dict)
    broken: bool = False
    _asked: list[Sequence[str]] = dataclasses.field(default_factory=list)

    @property
    def calls(self) -> Sequence[Sequence[str]]:
        """What it was asked, in order.

        Returns:
            The calls.
        """
        return self._asked

    def __call__(self, args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of the program.

        Returns:
            The answer, ``[]`` for a path the table does not hold.
        """
        self._asked.append(args)
        if self.broken:
            return "x"
        return next((v for k, v in self.answers.items() if k in args[-1]), "[]")


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Git:
    """A ``git`` that answers each subcommand.

    Attributes:
        branch: what ``rev-parse`` says is checked out.
        base: what ``merge-base`` says, or none when it fails.
    """

    branch: str = "branch"
    base: str | None = HEAD
    _tape: Table = dataclasses.field(default_factory=Table)

    @property
    def calls(self) -> Sequence[Sequence[str]]:
        """What it was asked, in order.

        Returns:
            The calls.
        """
        return self._tape.calls

    def __call__(self, args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of ``git``.

        Returns:
            The answer.

        Raises:
            outcomes.Failure: ``merge-base`` has no answer.
        """
        self._tape(args)
        if self.base is None and "merge-base" in args:
            raise outcomes.Failure.of(status=128, message="no merge base")
        answers = {"rev-parse": self.branch, "merge-base": self.base}
        return (answers.get(args[0]) or "") + "\n"


PR = handles.Handle(number=3, head="h" * 40, branch="br", fixes=())
REF = handles.Ref(repo="o/r", number=7)
SUBJECT = s.Subject(body_digest="b1", plan_digest="p1", tickets=[(REF, "t1")])
UNREVIEWED = s.Unreviewed(pr=PR, subject=SUBJECT)
DRAFT_UNREVIEWED = s.DraftUnreviewed(pr=PR, subject=SUBJECT)


def checked(
    ask: actions.Ask,
    overlap: str = "no signature changes",
    quarantine: str = "no failing test",
    race: str = "no race",
) -> actions.Ask:
    """Add what the lint asks of a review to an ask.

    Args:
        ask: the ask.
        overlap: what the review says of a change to a published signature.
        quarantine: what the review says of a failing test.
        race: what the review says of a race.

    Returns:
        The ask with the three statements.
    """
    return dataclasses.replace(
        ask, overlap_check=overlap, quarantine_check=quarantine, race_check=race
    )
