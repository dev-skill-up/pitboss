"""The edge as a test double that records what is written."""

import dataclasses
import json
import re
from collections.abc import Mapping, Sequence
from typing import NoReturn, Protocol

from pitboss import actions, outcomes
from pitboss import states as s
import pitboss.any_state as any_state
from pitboss import handles

HEAD = "a" * 40


def fail(status: int, message: str) -> NoReturn:
    """Fail as a program the edge called does.

    Args:
        status: its exit status.
        message: what it said.

    Raises:
        outcomes.Failure: always.
    """
    raise outcomes.Failure.of(status=status, message=message)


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


class Writing(Recording, Protocol):
    """A runner that also says which of its calls were writes."""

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
        remote: what the remote shows of the branch, empty when it shows none.
        push_raises: whether the push fails, after it was made.
    """

    branch: str = "branch"
    base: str | None = HEAD
    remote: str = HEAD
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

        Raises:
            outcomes.Failure: ``merge-base`` has no answer.
        """
        self._tape(args)
        if self.base is None and "merge-base" in args:
            fail(128, "no merge base")
        if args[0] == "push" and self.push_raises:
            fail(1, "rejected")
        if args[0] == "ls-remote":
            return f"{self.remote} refs/heads/{self.branch}\n" if self.remote else ""
        head = HEAD if "HEAD" in args and "--abbrev-ref" not in args else self.branch
        answers = {"rev-parse": head, "merge-base": self.base}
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


def _rows(text: str) -> list[object]:
    """Flatten a slurped answer into its rows.

    Args:
        text: the answer.

    Returns:
        The rows.
    """
    return [r for page in json.loads(text) for r in page]


def _after(tail: str, fields: Mapping[str, str]) -> Mapping[str, object]:
    """What GitHub would show once a write landed, by the read that shows it.

    Args:
        tail: the path under the repository.
        fields: the ``-f`` fields.

    Returns:
        The answer for each read path the write changes: a row to add to the rows
        already there for a list, an object for a ``dict``, ``None`` for a path that
        is gone.
    """
    number = "".join(re.findall(r"\d+", tail)[:1])
    ref = tail.startswith("git/refs/heads/")
    route = "git/refs/heads/N" if ref else re.sub(r"(?<=/)\d+(?=/|$)", "N", tail)
    routes: Mapping[str, Mapping[str, object]] = {
        "pulls/N/merge": {f"pulls/{number}": {"merged": True}},
        "pulls/N/ccr/ready_for_review": {f"pulls/{number}": {"draft": False}},
        "pulls/N/update-branch": {
            f"pulls/{number}": {"head": {"sha": "s"}, "base": {"ref": "main"}},
            "compare": {"behind_by": 0},
        },
        "issues/N/comments": {tail: [{"body": fields.get("body", "")}]},
        "actions/jobs/N/rerun": {
            f"actions/jobs/{number}": {"run_id": 5},
            "actions/runs/5": {"run_attempt": 2},
        },
        "issues/N": {tail: {"body": fields.get("body", "")}},
        "git/refs/heads/N": {
            "git/ref/heads/" + tail.removeprefix("git/refs/heads/"): None
        },
        "pulls": {"pulls?state=open": [{"number": 1}]},
        "issues": {"issues?state=all": [{"title": fields.get("title", "")}]},
        "actions/workflows/check.yml/dispatches": {
            "workflows/check.yml/runs": {"total_count": 1}
        },
    }
    return routes[route]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Landing:
    """A ``gh`` over a table that shows each write once it is made.

    Attributes:
        inner: answers what no write changed.
        lands: whether a write is shown.
        raises: whether a write raises, after it was made when it lands.
    """

    inner: Recording
    lands: bool = True
    raises: bool = False
    _shown: dict[str, object] = dataclasses.field(default_factory=dict)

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

        Raises:
            outcomes.Failure: a write that raises, or a read of a path that is gone.
        """
        asked = self.inner(args)
        if "-X" in args:
            tail = args[3].split("/", 3)[3]
            fields = dict(f.split("=", 1) for f in args[5::2])
            if self.lands:
                self._land(_after(tail, fields))
            if self.raises:
                fail(1, "HTTP 504")
            return asked
        shown = next((v for k, v in self._shown.items() if k in args[-1]), asked)
        if shown is None:
            fail(1, "HTTP 404")
        return shown if isinstance(shown, str) else json.dumps([shown])

    def _land(self, changes: Mapping[str, object]) -> None:
        """Keep what a write changed.

        Args:
            changes: the answer for each read path.
        """
        for path, new in changes.items():
            held = self._shown.get(path)
            old = _rows(held) if isinstance(held, str) else []
            self._shown[path] = (
                json.dumps([[*old, *new]]) if isinstance(new, list) else new
            )
