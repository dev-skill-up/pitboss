"""The edge as a test double that records what is written."""

import dataclasses
from collections.abc import Sequence

from pitboss import actions
from pitboss import states as s
from pitboss.states import Action as Verb

HEAD = "a" * 40


def mergeable(pr: s.Handle) -> s.Mergeable:
    """A PR that merges by one call.

    Args:
        pr: the PR.

    Returns:
        The state.
    """
    return s.Mergeable(pr=pr, how=s.Merge.DIRECT)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Spy:
    """The edge that records each write it is given.

    Attributes:
        recorded: the writes, in order.
    """

    recorded: list[actions.Write] = dataclasses.field(  # noqa: SLD803
        default_factory=list
    )

    def write(self, w: actions.Write) -> None:  # noqa: SLD303
        """Record a write.

        Args:
            w: the write.
        """
        self.recorded.append(w)


def ran(
    do: Verb, state: s.State, ask: actions.Ask = actions.Ask()
) -> tuple[actions.Outcome, Sequence[actions.Write]]:
    """Run an action against a spy.

    Args:
        do: the action.
        state: the state.
        ask: what the caller gives.

    Returns:
        The outcome and the writes.
    """
    spy = Spy()
    return actions.run(do, state, ask, spy), spy.recorded


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Git:
    """A ``git`` that answers each subcommand.

    Attributes:
        branch: what ``rev-parse`` says is checked out.
        base: what ``merge-base`` says, or none when it fails.
        calls: what it was asked.
    """

    branch: str = "branch"
    base: str | None = HEAD
    calls: list[Sequence[str]] = dataclasses.field(  # noqa: SLD801, SLD803
        default_factory=list
    )

    def __call__(self, args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of ``git``.

        Returns:
            The answer.

        Raises:
            actions.Failure: ``merge-base`` has no answer.
        """
        self.calls.append(args)
        if self.base is None and "merge-base" in args:
            raise actions.Failure(status=128, message="no merge base")
        answers = {"rev-parse": self.branch, "merge-base": self.base}
        return (answers.get(args[0]) or "") + "\n"


PR = s.Handle(number=3, head="h" * 40, branch="br", fixes=())
REF = s.Ref(repo="o/r", number=7)
SUBJECT = s.Subject(body_digest="b1", plan_digest="p1", tickets=[(REF, "t1")])


def checked(ask: actions.Ask) -> actions.Ask:
    """Add what the lint asks of a review to an ask.

    Args:
        ask: the ask.

    Returns:
        The ask with the three statements.
    """
    return dataclasses.replace(
        ask,
        overlap_check="no signature changes",
        quarantine_check="no failing test",
        race_check="no race",
    )
