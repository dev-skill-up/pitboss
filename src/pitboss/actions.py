"""Actions: each acts on one kind of state and does not branch.

What it would branch on is already in the state the parser gave.
"""

import dataclasses
from collections.abc import Mapping, Sequence
from typing import Never, Protocol, cast

from . import briefs
from . import states as s
from .states import Action as Verb

GRADE_TEXT = {s.Grade.APPROVED: "approved", s.Grade.CHANGES_NEEDED: "changes needed"}
VERDICT_TEXT = {s.Verdict.OK: "ok", s.Verdict.REFUSED: "refused"}
RULING_TEXT = {
    s.Ruling.STEPS: "do these steps",
    s.Ruling.ESCALATE: "escalate to the owner",
}


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Ask:
    """What the caller gives besides the state.

    Attributes:
        text: a comment or the grounds of a review.
        verdict: what a plan check says.
        plan: the grade of a review of the Plan.
        execution: the grade of the Execution, none when the review does not grade it.
        branch: the branch a PR is opened from.
        ruling: what a ruling says.
    """

    text: str = ""
    verdict: s.Verdict = s.Verdict.OK
    plan: s.Grade = s.Grade.APPROVED
    execution: Sequence[s.Grade] = ()
    branch: str = ""
    ruling: s.Ruling = s.Ruling.STEPS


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


Outcome = Done | Reported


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


def written(hub: Hub, w: Write) -> Done:
    """Write and say so.

    Args:
        hub: the edge that writes.
        w: the write.

    Returns:
        ``Done``.
    """
    hub.write(w)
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
        ``Done``.
    """
    return written(
        hub, Write(do=Verb.PUSH, number=state.pr.number, branch=state.pr.branch)
    )


def ticket_lines(subject: s.Subject) -> Sequence[str]:
    """Say each ticket the PR fixes with the digest of its body.

    Args:
        subject: what a review records.

    Returns:
        One line for each ticket, in the order of its address.
    """
    ordered = sorted(subject.tickets, key=lambda t: (t[0].repo, t[0].number))
    return [f"Ticket: {r.repo}#{r.number} {digest}" for r, digest in ordered]


def review_text(ask: Ask, state: s.Unreviewed | s.PlanEdited) -> str:
    """Compose a review comment in the form the queue reads.

    Args:
        ask: the grades and the grounds.
        state: the PR and what the review records.

    Returns:
        The comment.
    """
    overall = GRADE_TEXT[min([ask.plan, *ask.execution])]
    mine = state.subject
    lines = [
        f"Independent review (a separate reviewer agent, not the author) of head "
        f"{state.pr.head}: {overall}",
        f"Plan: {GRADE_TEXT[ask.plan]}",
        *[f"Execution: {GRADE_TEXT[g]}" for g in ask.execution],
        *[f"Verdict: {overall}" for _ in ask.execution],
        f"Body: {mine.body_digest}",
        f"Plan-digest: {mine.plan_digest}",
        *ticket_lines(mine),
        "",
        ask.text,
    ]
    return "\n".join(lines)


def review(state: s.Unreviewed | s.PlanEdited, ask: Ask, hub: Hub) -> Outcome:
    """Post a review of the head.

    Args:
        state: the PR.
        ask: the grades and the grounds.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    text = review_text(ask, state)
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
    text = f"Plan check\nPlan check: {VERDICT_TEXT[ask.verdict]}\n\n{ask.text}".rstrip()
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
    text = "\n".join(
        [
            f"Opus ruling at head {state.pr.head}.",
            f"Ruling: {RULING_TEXT[ask.ruling]}",
            f"Body: {state.subject.body_digest}",
            "",
            ask.text,
        ]
    )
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


def run(do: Verb, state: s.State, ask: Ask, hub: Hub) -> Outcome:
    """Run the action the machine named, on the state it named it for.

    Args:
        do: the action.
        state: the state.
        ask: what the caller gives.
        hub: the edge that writes.

    Returns:
        What happened.
    """
    return DO[do](cast(Never, state), ask, hub)  # noqa: SLD203
