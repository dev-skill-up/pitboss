"""The edge as a test double that records what is written."""

import dataclasses
from collections.abc import Mapping, MutableSequence, Sequence
from typing import NoReturn, Protocol

from pitboss import asks, outcomes, writes
from pitboss import states as s
import pitboss.any_state as any_state
from pitboss import handles
from pitboss.runner import Runner

HEAD = "a" * 40


def fail(status: int, message: str) -> NoReturn:
    """Fail as a program the edge called does.

    Args:
        status: its exit status.
        message: what it said.

    Returns:
        Never: it always raises.

    Raises:
        outcomes.Failure: always.
    """
    raise outcomes.Failure.of(status=status, message=message)


Result = tuple[outcomes.Outcome, Sequence[writes.Write]]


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

    _log: list[writes.Write] = dataclasses.field(default_factory=list)

    @property
    def recorded(self) -> Sequence[writes.Write]:
        """The writes, in order.

        Returns:
            The writes.
        """
        return self._log

    def write(self, w: writes.Write) -> None:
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


class Writing(Protocol):
    """A runner that remembers what it was asked, and which of it was a write."""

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

    @property
    def written(self) -> Sequence[Sequence[str]]:
        """What it was asked to write, in order.

        Returns:
            The writes.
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
        push_raises: whether the push fails.
    """

    branch: str = "branch"
    base: str | None = HEAD
    push_raises: bool = False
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
        """
        self._tape(args)
        if self.base is None and "merge-base" in args:
            fail(128, "no merge base")
        if "push" in args and self.push_raises:
            fail(1, "rejected")
        head = HEAD if "HEAD" in args and "--abbrev-ref" not in args else self.branch
        answers = {"rev-parse": head, "merge-base": self.base}
        return (answers.get(args[0]) or "") + "\n"


PR = handles.Handle(number=3, head="h" * 40, branch="br", fixes=())
REF = handles.Ref(repo="o/r", number=7)
SUBJECT = s.Subject(
    body_digest="b1", plan_digest="p1", tickets=[(REF, "t1")], markup=()
)
UNREVIEWED = s.Unreviewed(pr=PR, subject=SUBJECT)
DRAFT_UNREVIEWED = s.DraftUnreviewed(pr=PR, subject=SUBJECT)


def checked(
    ask: asks.Ask,
    overlap: str = "no signature changes",
    quarantine: str = "no failing test",
    race: str = "no race",
) -> asks.Ask:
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


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Answering:
    """A ``gh`` that answers each write with its own REST answer and reads nothing back.

    Attributes:
        inner: answers what is not a write.
        raises: whether a write raises.
    """

    inner: Recording
    raises: bool = False

    @property
    def calls(self) -> Sequence[Sequence[str]]:
        """What it was asked, in order.

        Returns:
            The calls.
        """
        return self.inner.calls

    @property
    def written(self) -> Sequence[Sequence[str]]:
        """What it was asked to write, in order.

        Returns:
            The writes.
        """
        return [c for c in self.inner.calls if "-X" in c]

    def __call__(self, args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of ``gh``.

        Returns:
            The answer.
        """
        asked = self.inner(args)
        if "-X" not in args:
            return asked
        return fail(1, "HTTP 504") if self.raises else asked


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Program:
    """A program that exits as it is told, and remembers what it was asked.

    Attributes:
        status: its exit status.
        message: what it says on standard error when it fails.
        answer: what it prints when it does not fail.
        only: the one subcommand that exits with ``status``, every call when empty.
        ran: the arguments of each call, in order.
    """

    status: int = 0
    message: str = ""
    answer: str = ""
    only: str = ""
    ran: MutableSequence[Sequence[str]] = dataclasses.field(default_factory=list)

    def __call__(self, args: Sequence[str]) -> str:
        """Run it once.

        Args:
            args: the arguments after the program.

        Returns:
            Its answer.

        Raises:
            outcomes.Failure: its status is not zero, for this subcommand.
        """
        self.ran.append(args)
        if self.status and self.only in ("", args[0]):
            raise outcomes.Failure.of(status=self.status, message=self.message)
        return self.answer


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Scripted:
    """A program whose answer to each command line is given, and remembers them.

    Attributes:
        answers: by the arguments joined with spaces, what it prints or the failure
            it exits with; any other command line prints nothing.
        calls: the arguments of each call, in order.
    """

    answers: Mapping[str, str | outcomes.Failure] = dataclasses.field(
        default_factory=dict
    )
    calls: MutableSequence[Sequence[str]] = dataclasses.field(default_factory=list)

    def __call__(self, args: Sequence[str]) -> str:
        """Run it once.

        Args:
            args: the arguments after the program.

        Returns:
            Its answer to them; a failure is raised, as the program exits with it.
        """
        self.calls.append(args)
        return answered(self.answers.get(" ".join(args), ""))


def answered(answer: str | outcomes.Failure) -> str:
    """Print an answer, or exit with it when it is a failure.

    Args:
        answer: what the program prints, or how it fails.

    Returns:
        What it prints.
    """
    if isinstance(answer, outcomes.Failure):
        return fail(answer.status, answer.message)
    return answer


def in_directory(program: Runner, directory: str) -> Runner:
    """Run a program in a directory, which it is given as its first argument.

    Args:
        program: the program.
        directory: where it runs.

    Returns:
        The program run there.
    """
    return lambda args: program([directory, *args])
