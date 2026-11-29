"""The brief of each state, read from the state's fields only."""

from . import states as s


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
        case s.Conflict(pr=pr):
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
        case s.Behind(pr=pr, gate=gate):
            gate_says = gate or "no gate"
            return f"PR #{pr.number}: update {pr.branch} from its base; {gate_says}"
        case _:
            return brief_crossed(state)


def brief_crossed(state: s.PullState) -> str:
    """Say what to do about a PR whose check fails on a file of another repository.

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
        case s.PlanUnchecked(pr=pr):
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
        case s.ReviewRefused(pr=pr, reason=reason) | s.DraftReviewRefused(
            pr=pr, reason=reason
        ):
            return (
                f"PR #{pr.number}: the lint refused the review, review again: {reason}"
            )
        case s.Ungated(pr=pr):
            return (  # noqa: SLD801
                f"PR #{pr.number}: the gate has no approving review of head {pr.head}"
            )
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
            waits = ", ".join(f"{r.repo}#{r.number}" for r in on)  # noqa: SLD801
            return f"PR #{pr.number}: cannot be worked on until {waits}"
        case s.DraftUnreviewed(pr=pr):
            return (
                f"PR #{pr.number}: review the Plan of head {pr.head}; "
                "the Execution waits until it leaves draft"
            )
        case s.Unreviewed(pr=pr):
            return f"PR #{pr.number}: review head {pr.head}"  # noqa: SLD801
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
        case s.PlanEdited(pr=pr, pinned=pinned) | s.DraftPlanEdited(
            pr=pr, pinned=pinned
        ):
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
        case s.DraftNeedsE2E(pr=pr):
            return f"PR #{pr.number}: run the e2e checks"
        case s.DraftApproved(pr=pr):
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
        case s.Queued(pr=pr):
            return f"PR #{pr.number}: auto-merge is enabled; wait for the queue"
        case _:
            return f"PR #{state.pr.number}: merge it"


def brief_ticket(state: s.PullState | s.TicketState) -> str:
    """Say what to do about a ticket.

    Args:
        state: the state.

    Returns:
        One line.
    """
    match state:
        case s.TicketClosed(number=number):
            return f"ticket #{number}: closed"
        case s.Unprioritized(number=number):
            return f"ticket #{number}: no priority label; only the owner sets it, skip"
        case s.TicketNeedsPr(number=number, form=form):
            return f"ticket #{number}: open a PR for {form.title}"
        case s.TicketHasPr(number=number, pull=pull):
            return f"ticket #{number}: wait for PR #{pull}"
        case _:
            return brief_pull(state)


def brief(state: s.State) -> str:
    """Say what to do about a state.

    Args:
        state: the state.

    Returns:
        One line: the instruction, with what the state carries.
    """
    match state:
        case s.Unparseable(number=number, source=source, field=field, value=value):
            return (
                f"#{number}: fix the parsing issue: {source.name} "
                f"field {field} held {value}"
            )
        case _:
            return brief_ticket(state)
