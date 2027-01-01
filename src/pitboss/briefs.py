"""The brief of each state, read from the state's fields only."""

import datetime
from collections.abc import Mapping

from . import handles
from . import kinds, markup
from . import states as s
from . import any_state
from . import pressure_states
from . import ticket_briefs, ticket_states
from .kinds import Tag

WAITED = {
    Tag.CHECKS_PENDING: "wait for the checks",
    Tag.UNARMED: "enable auto-merge, it merges once these pass:",
    Tag.BODY_REFUSED: "the lint refused the PR body: edit it, then wait for the lint",
    Tag.RECHECK_MISSING: "no run at the head of the required checks",
    Tag.DRAFT_CHECKS_PENDING: "wait for the checks of the draft:",
}


def pr_line(pr: handles.Handle, what: str) -> str:
    """Say a PR's number, then what to do about it.

    Args:
        pr: the PR.
        what: the instruction.

    Returns:
        One line.
    """
    return f"PR #{pr.number}: {what}"


def brief_pull(state: s.PullState) -> str:
    """Say what to do about a PR that is held up before its review.

    Args:
        state: the state.

    Returns:
        One line: the instruction, with what the state carries.
    """
    match state:
        case s.RulingSteps(pr=pr, steps=steps):
            return f"PR #{pr.number}: do the steps of the ruling, then say so: {steps}"
        case s.RulingOwner(pr=pr, words=words):
            return f"PR #{pr.number}: the ruling goes to the owner: {words}"
        case s.NoSections(pr=pr, missing=missing):
            return f"PR #{pr.number}: add the sections {', '.join(missing)} to the body"
        case s.Plain(tag=Tag.NO_SECRETS, pr=pr):
            how = "a Dependabot run gets no Actions secrets; run check.yml as a person"
            return pr_line(pr, f"{how} on {pr.branch}")
        case s.Plain(tag=Tag.CONFLICT, pr=pr):
            return f"PR #{pr.number}: resolve the conflict on {pr.branch}"
        case _:
            return brief_stale(state)


def brief_stale(state: s.PullState) -> str:
    """Say what to do about a PR that is behind its base or failed before a change.

    Args:
        state: the state.

    Returns:
        One line.
    """
    match state:
        case s.Outdated(pr=pr, checks=checks, jobs=jobs):
            names = [*checks, *[j.name for j in jobs]]
            return (
                f"PR #{pr.number}: {', '.join(names)} "
                "failed before what it reads changed; run it again"
            )
        case s.RecheckReady(pr=pr, job=job):
            return pr_line(pr, f"recheck {job.name}: run its job {job.id} again")
        case s.Behind(pr=pr, gate=gate):
            gate_says = gate or "no gate"
            return f"PR #{pr.number}: update {pr.branch} from its base; {gate_says}"
        case _:
            return brief_crossed(state)


# The states whose brief is one instruction, by their tag.
SAID = {
    Tag.PULL_MERGED: "merged, nothing to do",
    Tag.PULL_CLOSED: "closed unmerged, nothing to do",
    Tag.RELOCK: "a relock PR: run `bats pins-check` on it and merge it when it exits 0",
    Tag.RELOCK_QUEUEABLE: (
        "a relock PR whose base keeps a merge queue: run `bats pins-check` on it and "
        "enable its auto-merge when it exits 0"
    ),
    Tag.RELOCK_UNGATED: (
        "a relock PR whose gate is pending: run `bats pins-check` on it and, "
        "when it exits 0, post the gate review"
    ),
}


def brief_crossed(state: s.PullState) -> str:
    """Say what to do about a PR whose check fails on another repository's file.

    The daily relock's PR, whose review is not pitboss's, and one that ended are too.

    Args:
        state: the state.

    Returns:
        One line.
    """
    match state:
        case s.CrossRepo(pr=pr, causes=causes):
            why = "; ".join(
                f"{c.check} fails on {c.path} of {c.repo}: {c.message}" for c in causes
            )
            how = "fix it in the other repository, then run the check again"
            return f"PR #{pr.number}: {how}: {why}"
        case s.Plain(tag=tag, pr=pr) if tag in SAID:
            return pr_line(pr, SAID[tag])
        case _:
            return brief_check(state)


def brief_check(state: s.PullState) -> str:
    """Say what to do about a PR whose checks or plan check ask for something.

    Args:
        state: the state.

    Returns:
        One line.
    """
    match state:
        case s.CheckRed(tag=Tag.RELOCK_RED, pr=pr, failed=failed):
            why = f"a relock PR whose checks failed: {', '.join(failed)}"
            return pr_line(pr, f"{why}; its next relock replaces its head")
        case s.CheckRed(pr=pr, failed=failed):
            return f"PR #{pr.number}: fix the failed checks {', '.join(failed)}"
        case s.Subjected(tag=Tag.PLAN_UNCHECKED, pr=pr):
            return f"PR #{pr.number}: check the Plan; {markup.RULE}"
        case s.PlanRefused(pr=pr, grounds=grounds):
            return f"PR #{pr.number}: the plan check refused the Plan: {grounds}"
        case _:
            return brief_gate(state)


def brief_gate(state: s.PullState) -> str:
    """Say what to do about a PR whose review the lint or the gate wants again.

    Args:
        state: the state.

    Returns:
        One line.
    """
    match state:
        case s.Refused(pr=pr, reason=reason):
            return pr_line(pr, f"the lint refused the review, review again: {reason}")
        case s.Subjected(tag=Tag.UNGATED, pr=pr):
            return pr_line(pr, f"the gate has no approving review of head {pr.head}")
        case _:
            return brief_waiting(state)


def brief_waiting(state: s.PullState) -> str:
    """Say what to do about a PR that waits for something or for a review.

    Args:
        state: the state.

    Returns:
        One line.
    """
    match state:
        case s.Blocked(pr=pr, on=on):
            return pr_line(pr, f"cannot be worked on until {handles.waits_of(on)}")
        case s.Subjected(tag=Tag.DRAFT_UNREVIEWED, pr=pr):
            how = "the Execution waits until it leaves draft"
            return pr_line(
                pr, f"review the Plan of head {pr.head}; {how}; {markup.RULE}"
            )
        case s.Subjected(tag=Tag.UNREVIEWED, pr=pr):
            return f"PR #{pr.number}: review head {pr.head}; {markup.RULE}"
        case _:
            return brief_review(state)


def brief_review(state: s.PullState) -> str:
    """Say what to do about a PR that waits for a review or a worker.

    Args:
        state: the state.

    Returns:
        One line.
    """
    match state:
        case s.Pinned(pr=pr, pinned=pinned):
            return f"PR #{pr.number}: the Plan changed since the review pinned {pinned}"
        case s.Rejected(pr=pr, reasons=reasons, tag=Tag.REJECTED_AFTER_RULING):
            how = "asked for changes after the ruling's steps; paused for the owner"
            return pr_line(pr, f"{how}: {reasons}")
        case s.Rejected(pr=pr, reasons=reasons):
            return f"PR #{pr.number}: answer the review: {reasons}"
        case s.RejectedAgain(pr=pr, reasons=reasons):
            return f"PR #{pr.number}: rejected twice, rule on: {reasons}"
        case _:
            return brief_wait(state)


def brief_wait(state: s.PullState) -> str:
    """Say what to do about a PR that is approved.

    Args:
        state: the state.

    Returns:
        One line.
    """
    match state:
        case s.Plain(tag=Tag.DRAFT_NEEDS_E2E, pr=pr):
            return f"PR #{pr.number}: run the e2e checks"
        case s.Plain(tag=Tag.DRAFT_APPROVED, pr=pr):
            return f"PR #{pr.number}: mark it ready"
        case s.ChecksPending(pr=pr, pending=pending, tag=tag):
            return pr_line(pr, f"{WAITED[tag]} {', '.join(pending)}")
        case s.Held(pr=pr, waiting=waiting, why=why):
            return f"PR #{pr.number}: {waiting} is held by {why}"
        case _:
            return brief_merge(state)


def brief_merge(state: s.PullState) -> str:
    """Say what to do about a PR that is approved and green.

    Args:
        state: the state.

    Returns:
        One line.
    """
    match state:
        case s.Queueable(pr=pr, repo=repo):
            return (
                f"PR #{pr.number}: enable auto-merge (merge queue) for "
                f"{repo}#{pr.number} at head {pr.head}"
            )
        case s.Plain(tag=Tag.QUEUED, pr=pr):
            return (
                f"PR #{pr.number}: in the merge queue or bound for it; "
                "wait for the queue"
            )
        case _:
            return f"PR #{state.pr.number}: merge it"


# What a ticket that is not worked says, by its tag; only the owner sets a label.
UNWORKED: Mapping[Tag, str] = {
    Tag.UNPRIORITIZED: "no priority label; only the owner sets it, skip",
    Tag.TICKET_LOW_PRIORITY: "p3, never worked; only the owner raises it, skip",
}
STOPPED = (
    ticket_states.TicketNeedsPr,
    ticket_states.TicketPressed,
    ticket_states.TicketHasPr,
    ticket_states.TicketConditional,
    ticket_states.TicketSplit,
    ticket_states.TicketPiece,
    ticket_states.TicketBlocked,
)


def brief_ticket(state: s.PullState | ticket_states.TicketState) -> str:
    """Say what to do about a ticket.

    Args:
        state: the state.

    Returns:
        One line.
    """
    match state:
        case ticket_states.Numbered(number=number, tag=tag):
            return f"ticket #{number}: {UNWORKED[tag]}"
        case ticket_states.TicketReopened():
            return ticket_briefs.brief_reopened(state)
        case _ if isinstance(state, STOPPED):
            return ticket_briefs.brief_stopped(state)
        case _:
            return brief_pull(state)


def aged(age: datetime.timedelta) -> str:
    """Say how long something waited.

    Args:
        age: the time.

    Returns:
        Whole hours and minutes, ``2h31m``.
    """
    hours, rest = divmod(int(age.total_seconds()) // 60, 60)
    return f"{hours}h{rest:02d}m"


def brief_pressure(state: pressure_states.Pressure) -> str:
    """Say the state of the runners, on one line.

    Args:
        state: the state.

    Returns:
        ``runner pressure:`` and the state with what it carries.
    """
    match state:
        case pressure_states.Queue(jobs=jobs):
            return (
                f"runner pressure: Queue({jobs}): push, PR, merge and re-run are held"
            )
        case pressure_states.Backlog(runs=runs, running=running, oldest_age=age):
            said = f"Backlog({runs}, {running}, {aged(age)})"
            return f"runner pressure: {said}: push, PR, merge and re-run are held"
        case _:
            return brief(state)


def unparsed(state: kinds.Unparseable) -> str:
    """Say what to do about an input that was not classified.

    Args:
        state: the state.

    Returns:
        One line: fix the parse, or, for a read gh refused, the access or the text
        that names what was read (pitboss#690).
    """
    if state.tag is Tag.UNREAD:
        return (
            f"#{state.number}: gh refused to read {state.value}, so nothing was "
            f"parsed: give the access, or fix the text that names it: gh: {state.said}"
        )
    said = f"{state.source.name} field {state.field} held {state.value}"
    return f"#{state.number}: fix the parsing issue: {said}"


def brief(state: any_state.State) -> str:
    """Say what to do about a state.

    Args:
        state: the state.

    Returns:
        One line: the instruction, with what the state carries.
    """
    match state:
        case any_state.Overdue(was=was, on=on, until=until, waited=waited):
            return (
                f"{brief(was)}; it waited on {on.name} for {aged(waited)}, more "
                f"than the {aged(until)} it may"
            )
        case kinds.Unparseable():
            return unparsed(state)
        case _:
            return brief_ticket(state)
