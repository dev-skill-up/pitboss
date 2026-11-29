"""Actions: each acts on one kind of state and does not branch.

What it would branch on is already in the state the parser gave.
"""

import dataclasses
from collections.abc import Mapping, Sequence, Set
from typing import Never, Protocol, cast

from . import briefs, composed
from . import states as s
from .asks import Ask as Ask
from .states import Action as Verb


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Write:
    """One write, with what the edge needs.

    Attributes:
        do: the action.
        number: the PR or ticket, 0 for a new ticket.
        text: the comment or title.
        branch: the PR's branch.
        node: the PR's node id.
        head: the PR's head sha.
    """

    do: Verb
    number: int = 0
    text: str = ""
    branch: str = ""
    node: str = ""
    head: str = ""


class Hub(Protocol):
    """The edge that writes."""

    def write(self, w: Write) -> None:
        """Write one action.

        Args:
            w: the write.
        """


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


class Refusal(Exception):
    """The edge refuses a write it cannot show is safe."""


Outcome = Done | Reported | Refused


class Act(Protocol):
    """An action: it takes the kind of state it acts for."""

    def __call__(self, state: Never, ask: "Ask", hub: Hub) -> Outcome:
        """Act on a state.

        Args:
            state: the state.
            ask: what the caller gives.
            hub: the edge that writes.

        Returns:
            What happened.
        """


def written(hub: Hub, w: Write) -> Done | Refused:
    """Write and say so.

    Args:
        hub: the edge that writes.
        w: the write.

    Returns:
        ``Done``.
    """
    try:
        hub.write(w)
    except Refusal as refusal:
        return Refused(do=w.do, why=str(refusal))
    return Done(do=w.do)


def merge(state: s.Mergeable, ask: Ask, hub: Hub) -> Outcome:
    """Merge the PR.

    Args:
        state: the PR.
        ask: unused.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    return written(hub, Write(do=Verb.MERGE, number=state.pr.number))


def undraft(state: s.DraftApproved, ask: Ask, hub: Hub) -> Outcome:
    """Mark the PR ready.

    Args:
        state: the PR.
        ask: unused.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    return written(
        hub, Write(do=Verb.UNDRAFT, number=state.pr.number, node=state.pr.node)
    )


def update_branch(state: s.Conflict, ask: Ask, hub: Hub) -> Outcome:
    """Merge the base into the PR's branch.

    Args:
        state: the PR.
        ask: unused.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    return written(hub, Write(do=Verb.UPDATE_BRANCH, number=state.pr.number))


def dispatch(state: s.DraftNeedsE2E, ask: Ask, hub: Hub) -> Outcome:
    """Start the checks on the PR's branch.

    Args:
        state: the PR.
        ask: unused.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    return written(hub, Write(do=Verb.DISPATCH, branch=state.pr.branch))


def push(
    state: s.RulingSteps | s.NoSections | s.CheckRed | s.PlanApproved | s.Rejected,
    ask: Ask,
    hub: Hub,
) -> Outcome:
    """Push the checked-out head to the PR's branch.

    Args:
        state: the PR.
        ask: unused.
        hub: the edge that pushes.

    Returns:
        ``Done``, or ``Refused`` when the edge cannot show the push is the PR's.
    """
    return written(
        hub,
        Write(
            do=Verb.PUSH,
            number=state.pr.number,
            branch=state.pr.branch,
            head=state.pr.head,
        ),
    )


def review(
    state: s.Unreviewed | s.PlanEdited | s.DraftUnreviewed,  # noqa: SLD801
    ask: Ask,
    hub: Hub,  # noqa: SLD801
) -> Outcome:
    """Post a review of the head.

    Args:
        state: the PR.
        ask: the grades and the grounds.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    text = composed.review_text(ask, state)
    return written(hub, Write(do=Verb.REVIEW, number=state.pr.number, text=text))


def plan_check(state: s.PlanUnchecked | s.PlanRefused, ask: Ask, hub: Hub) -> Outcome:
    """Post a plan check.

    Args:
        state: the PR.
        ask: what the check says.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    text = composed.plan_check_text(ask)
    return written(hub, Write(do=Verb.PLAN_CHECK, number=state.pr.number, text=text))


def ruling(state: s.RejectedAgain, ask: Ask, hub: Hub) -> Outcome:
    """Post the ruling.

    Args:
        state: the PR.
        ask: the ruling.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    text = composed.ruling_text(ask, state)
    return written(hub, Write(do=Verb.RULING, number=state.pr.number, text=text))


def pr_create(state: s.TicketNeedsPr, ask: Ask, hub: Hub) -> Outcome:
    """Open a draft PR for the ticket.

    Args:
        state: the ticket.
        ask: the branch.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    w = Write(
        do=Verb.PR_CREATE, number=state.number, text=state.title, branch=ask.branch
    )
    return written(hub, w)


def report(state: s.State, ask: Ask, hub: Hub) -> Outcome:
    """Say the brief of the state.

    Args:
        state: the state.
        ask: unused.
        hub: unused.

    Returns:
        The brief.
    """
    return Reported(brief=briefs.brief(state))


def file_ticket(ask: Ask, hub: Hub) -> Outcome:
    """File a new ticket: nothing exists yet, so there is no state.

    Args:
        ask: the title.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    return written(hub, Write(do=Verb.FILE_TICKET, text=ask.text))


DO: Mapping[Verb, Act] = {
    Verb.MERGE: merge,
    Verb.UNDRAFT: undraft,
    Verb.UPDATE_BRANCH: update_branch,
    Verb.DISPATCH: dispatch,
    Verb.PUSH: push,
    Verb.REVIEW: review,
    Verb.PLAN_CHECK: plan_check,
    Verb.RULING: ruling,
    Verb.PR_CREATE: pr_create,
    Verb.REPORT: report,
}


NOTHING = Ask()
TAKES: Mapping[Verb, Set[str]] = {
    Verb.REVIEW: frozenset({"text", "plan", "execution"}),
    Verb.PLAN_CHECK: frozenset({"text", "verdict"}),
    Verb.RULING: frozenset({"text", "ruling"}),
    Verb.PR_CREATE: frozenset({"branch"}),
}


def unasked(do: Verb, ask: Ask) -> Sequence[str]:
    """Name what the caller gave that ``do`` does not take.

    Args:
        do: the action.
        ask: what the caller gives.

    Returns:
        The fields that differ from their defaults and are not the action's.
    """
    return [
        f.name
        for f in dataclasses.fields(Ask)
        if f.name not in TAKES.get(do, frozenset())
        and getattr(ask, f.name) != getattr(NOTHING, f.name)
    ]


def run(do: Verb, state: s.State, ask: Ask, hub: Hub) -> Outcome:
    """Run the action the machine named, on the state it named it for.

    Args:
        do: the action.
        state: the state.
        ask: what the caller gives.
        hub: the edge that writes.

    Returns:
        What happened; ``Refused`` when the caller gave what ``do`` does not take.
    """
    unused = unasked(do, ask)
    if unused:
        return Refused(do=do, why=f"{do.name} does not take {', '.join(unused)}")
    return DO[do](cast(Never, state), ask, hub)  # noqa: SLD203
