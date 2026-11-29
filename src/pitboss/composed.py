"""The comments the actions write, in the forms the parser reads."""

from collections.abc import Sequence

from . import asks
from . import states as s

GRADE_TEXT = {s.Grade.APPROVED: "approved", s.Grade.CHANGES_NEEDED: "changes needed"}
VERDICT_TEXT = {s.Verdict.OK: "ok", s.Verdict.REFUSED: "refused"}
RULING_TEXT = {
    s.Ruling.STEPS: "do these steps",
    s.Ruling.ESCALATE: "escalate to the owner",
}


def ticket_lines(subject: s.Subject) -> Sequence[str]:
    """Say each ticket the PR fixes with the digest of its body.

    Args:
        subject: what a review records.

    Returns:
        One line for each ticket, in the order of its address.
    """
    ordered = sorted(subject.tickets, key=lambda t: (t[0].repo, t[0].number))
    return [f"Ticket: {r.repo}#{r.number} {digest}" for r, digest in ordered]


def review_text(
    ask: asks.Ask,
    state: s.Unreviewed | s.PlanEdited | s.DraftUnreviewed | s.DraftPlanEdited,
) -> str:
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


def plan_check_text(ask: asks.Ask) -> str:
    """Compose a plan check comment in the form the queue reads.

    Args:
        ask: what the check says.

    Returns:
        The comment.
    """
    return f"Plan check\nPlan check: {VERDICT_TEXT[ask.verdict]}\n\n{ask.text}".rstrip()


def ruling_text(ask: asks.Ask, state: s.RejectedAgain) -> str:
    """Compose a ruling comment in the form the queue reads.

    Args:
        ask: the ruling.
        state: the PR and what the ruling records.

    Returns:
        The comment.
    """
    return "\n".join(
        [
            f"Opus ruling at head {state.pr.head}.",
            f"Ruling: {RULING_TEXT[ask.ruling]}",
            f"Body: {state.subject.body_digest}",
            "",
            ask.text,
        ]
    )


def rerun_text(state: s.Outdated) -> str:
    """Compose the comment that runs the checks that listen for comments again.

    Args:
        state: the PR and its stale statuses.

    Returns:
        The comment.
    """
    return f"Run {', '.join(state.checks)} again at head {state.pr.head}."


def blocked_text(on: Sequence[s.Ref]) -> str:
    """Compose the line the parser reads as a dependency.

    Args:
        on: the items the PR cannot be worked on until.

    Returns:
        The comment.
    """
    waits = ", ".join(f"{r.repo}#{r.number}" for r in on)  # noqa: SLD801
    return f"This cannot be worked on until {waits}."
