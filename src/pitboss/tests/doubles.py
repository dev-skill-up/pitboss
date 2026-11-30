"""The edge as a test double that records what is written."""

import dataclasses
import json
import re
from collections.abc import Mapping, MutableMapping, Sequence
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

    Returns:
        Never: it always raises.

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

    def write(self, w: actions.Write) -> int:
        """Record a write.

        Args:
            w: the write.

        Returns:
            0: nothing was made.
        """
        self._log.append(w)
        return 0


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
        """
        self._tape(args)
        if self.base is None and "merge-base" in args:
            fail(128, "no merge base")
        if "push" in args and self.push_raises:
            fail(1, "rejected")
        if "ls-remote" in args:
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


# What GitHub shows once a write is made, by the route of the write: for each read
# path, the object or the rows it then shows. ``{n}`` is the number in the route (the
# branch of a ref), ``{body}`` and ``{title}`` the fields of the write.
SHOWN_AFTER: Mapping[str, Mapping[str, object]] = {
    "pulls/N/merge": {"pulls/{n}": {"merged": True}},
    "pulls/N/ccr/ready_for_review": {"pulls/{n}": {"draft": False}},
    "pulls/N/update-branch": {
        "pulls/{n}": {"head": {"sha": "s"}, "base": {"ref": "main"}},
        "compare": {"behind_by": 0},
    },
    "issues/N/comments": {"issues/{n}/comments": [{"body": "{body}"}]},
    "actions/jobs/N/rerun": {
        "actions/jobs/{n}": {"run_id": 5},
        "actions/runs/5": {"run_attempt": 2},
    },
    "issues/N": {"issues/{n}": {"body": "{body}"}},
    "git/refs/heads/N": {"git/ref/heads/{n}": None},
    "pulls": {"pulls?state=open": [{"number": 1}]},
    "issues": {"issues/7": {"title": "{title}"}},
    "actions/workflows/check.yml/dispatches": {
        "workflows/check.yml/runs": {"total_count": 1}
    },
}


# What GitHub answers a write that makes something new: its number.
MADE = {"issues": '{"number": 7}'}


def filled(value: object, fields: Mapping[str, str]) -> object:
    """Fill the fields of a write into a template of what GitHub shows.

    Args:
        value: the template: text, a list, an object or something else.
        fields: the fields of the write.

    Returns:
        The same shape, with each text formatted.
    """
    if isinstance(value, str):
        return value.format(**fields)
    if isinstance(value, list):
        return [filled(v, fields) for v in value]
    if isinstance(value, dict):
        return {k: filled(v, fields) for k, v in value.items()}
    return value


def after(tail: str, fields: Mapping[str, str]) -> Mapping[str, object]:
    """Say what GitHub shows once a write is made.

    Args:
        tail: the path of the write under the repository.
        fields: the ``-f`` fields of the write.

    Returns:
        The answer for each read path the write changes: a list of rows to add to the
        rows already there, an object, or ``None`` for a path that is gone.
    """
    ref = tail.startswith("git/refs/heads/")
    shape = "git/refs/heads/N" if ref else re.sub(r"(?<=/)\d+(?=/|$)", "N", tail)
    number = (
        tail.removeprefix("git/refs/heads/")
        if ref
        else "".join(re.findall(r"\d+", tail)[:1])
    )
    return {
        path.format(n=number): filled(found, fields)
        for path, found in SHOWN_AFTER[shape].items()
    }


def kept(shown: MutableMapping[str, object], changes: Mapping[str, object]) -> None:
    """Keep what a write changed, rows added to the rows already shown.

    Args:
        shown: what is shown, by read path.
        changes: what the write changed.
    """
    for path, new in changes.items():
        held = shown.get(path)
        old = json.loads(held) if isinstance(held, str) else []
        rows = [r for page in old for r in page]
        shown[path] = json.dumps([[*rows, *new]]) if isinstance(new, list) else new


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
        """
        asked = self.inner(args)
        if "-X" in args:
            fields = dict(f.split("=", 1) for f in args[5::2])
            tail = args[3].split("/", 3)[3]
            if self.lands:
                kept(self._shown, after(tail, fields))
            return fail(1, "HTTP 504") if self.raises else MADE.get(tail, asked)
        shown = next((v for k, v in self._shown.items() if k in args[-1]), asked)
        if shown is None:
            fail(1, "HTTP 404")
        return shown if isinstance(shown, str) else json.dumps([shown])
