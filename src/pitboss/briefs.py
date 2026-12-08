"""The brief of each state, read from the state's fields only."""

import datetime

from . import composed
from . import handles
from . import kinds
from . import states as s
from . import any_state
from . import pressure_states
from . import ticket_states
from .kinds import Tag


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


def brief_crossed(state: s.PullState) -> str:
    """Say what to do about a PR whose check fails on another repository's file.

    The daily relock's PR is said here too: its review is not pitboss's.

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
        case s.Plain(tag=Tag.RELOCK, pr=pr):
            return pr_line(pr, "a relock PR: its review is `bats pins-check`")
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
        case s.CheckRed(pr=pr, failed=failed):
            return f"PR #{pr.number}: fix the failed checks {', '.join(failed)}"
        case s.Subjected(tag=Tag.PLAN_UNCHECKED, pr=pr):
            return f"PR #{pr.number}: check the Plan"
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
            return pr_line(pr, f"cannot be worked on until {composed.waits_of(on)}")
        case s.Subjected(tag=Tag.DRAFT_UNREVIEWED, pr=pr):
            how = "the Execution waits until it leaves draft"
            return pr_line(pr, f"review the Plan of head {pr.head}; {how}")
        case s.Subjected(tag=Tag.UNREVIEWED, pr=pr):
            return f"PR #{pr.number}: review head {pr.head}"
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
        case s.ChecksPending(pr=pr, pending=pending):
            return f"PR #{pr.number}: wait for the checks {', '.join(pending)}"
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
                f"{repo}#{pr.number} at head {pr.head} with the GitHub MCP tool "
                "enable_pr_auto_merge"
            )
        case s.Plain(tag=Tag.QUEUED, pr=pr):
            return f"PR #{pr.number}: auto-merge is enabled; wait for the queue"
        case _:
            return f"PR #{state.pr.number}: merge it"


STOPPED = (
    ticket_states.TicketNeedsPr,
    ticket_states.TicketPressed,
    ticket_states.TicketHasPr,
    ticket_states.TicketConditional,
    ticket_states.TicketSplit,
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
        case ticket_states.Numbered(tag=Tag.TICKET_CLOSED, number=number):
            return f"ticket #{number}: closed"
        case ticket_states.Numbered(number=number):
            return f"ticket #{number}: no priority label; only the owner sets it, skip"
        case _ if isinstance(state, STOPPED):
            return brief_stopped(state)
        case _:
            return brief_pull(state)


def brief_stopped(
    state: (
        ticket_states.TicketNeedsPr
        | ticket_states.TicketPressed
        | ticket_states.TicketHasPr
        | ticket_states.TicketConditional
        | ticket_states.TicketSplit
        | ticket_states.TicketBlocked
    ),
) -> str:
    """Say what a ticket that is not opened a PR for yet waits for.

    Args:
        state: the state.

    Returns:
        One line.
    """
    match state:
        case ticket_states.TicketNeedsPr(number=number, form=form):
            return f"ticket #{number}: open a PR for {form.title}"
        case ticket_states.TicketPressed():
            return brief_pressed(state)
        case ticket_states.TicketHasPr(number=number, pull=pull):
            return f"ticket #{number}: wait for PR #{pull}"
        case ticket_states.TicketConditional():
            return brief_condition(state)
        case ticket_states.TicketSplit():
            return brief_split(state)
        case _:
            return brief_blocked(state)


def brief_split(state: ticket_states.TicketSplit) -> str:
    """Say a ticket that is a piece of open items.

    Args:
        state: the state.

    Returns:
        One line, which begins with the number and says ``SPLIT``.
    """
    return (
        f"ticket #{state.number}: SPLIT: a piece of "
        f"{composed.waits_of(state.parents)}; "
        "fold it into the parent, do not work it"
    )


def brief_pressed(state: ticket_states.TicketPressed) -> str:
    """Say a ticket to start while the runners are under pressure.

    Args:
        state: the state.

    Returns:
        One line.
    """
    return (
        f"ticket #{state.number}: start a worker on {state.form.title}; its push, "
        "PR, merge and re-run are held by runner pressure, local work goes on"
    )


def brief_condition(state: ticket_states.TicketConditional) -> str:
    """Say the words a ticket waits for, which name no item.

    Args:
        state: the state.

    Returns:
        One line.
    """
    return f"ticket #{state.number}: wait until {'; '.join(state.conditions)}"


def brief_blocked(state: ticket_states.TicketBlocked) -> str:
    """Say the items a ticket waits for.

    Args:
        state: the state.

    Returns:
        One line.
    """
    return (
        f"ticket #{state.number}: cannot be worked on until "
        f"{composed.waits_of(state.refs)}"
    )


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
        case pressure_states.Clear():
            return "runner pressure: Clear"
        case _:
            return brief(state)


def brief(state: any_state.State) -> str:
    """Say what to do about a state.

    Args:
        state: the state.

    Returns:
        One line: the instruction, with what the state carries.
    """
    match state:
        case kinds.Unparseable(number=number, source=source, field=field, value=value):
            return (
                f"#{number}: fix the parsing issue: {source.name} "
                f"field {field} held {value}"
            )
        case _:
            return brief_ticket(state)
