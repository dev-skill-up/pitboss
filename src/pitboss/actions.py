"""Actions: each acts on one kind of state and does not branch.

What it would branch on is already in the state the parser gave.
"""

from collections.abc import Sequence

from . import composed
from . import kinds
from .handles import Handle
from . import states as s
from . import ticket_states
from .asks import Ask as Ask
from .writes import Hub as Hub
from .writes import Write as Write
from .writes import written as written
from .outcomes import Done as Done
from .outcomes import Outcome as Outcome
from .outcomes import unless_mergeable
from .kinds import Action as Verb

# The states each action is written for (``dispatch`` guards them).
Branching = s.Plain | s.Behind
Arming = s.Plain | s.Queueable | s.ChecksPending
Pushing = s.CheckRed | s.Rejected
Reviewing = composed.Reviewable
PlanChecking = s.Subjected | s.PlanRefused
# The write that lands a relock, by how its base takes a PR (pitboss#709).
LANDS = {kinds.Tag.RELOCK: Verb.MERGE, kinds.Tag.RELOCK_QUEUEABLE: Verb.ENQUEUE}


def merge_at_head(pr: Handle, hub: Hub) -> Outcome:
    """Merge a PR at the head that was read: GitHub refuses it when the head moved.

    Args:
        pr: the PR.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    return written(hub, Write(do=Verb.MERGE, number=pr.number, head=pr.head))


def pins_checked(pr: Handle, hub: Hub) -> Outcome:
    """Run ``bats pins-check`` on a PR's head; a check that fails raises.

    Args:
        pr: the PR.
        hub: the edge that checks.

    Returns:
        ``Done``.
    """
    return written(
        hub, Write(do=Verb.PINS_CHECK, number=pr.number, branch=pr.base, head=pr.head)
    )


def merge(state: s.Plain, ask: Ask, hub: Hub) -> Outcome:
    """Merge the PR.

    Args:
        state: the PR.
        ask: unused.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    return merge_at_head(state.pr, hub)


def enqueue(state: Arming, ask: Ask, hub: Hub) -> Outcome:
    """Enable auto-merge on the PR, so it merges, or the queue takes it, on green.

    Args:
        state: the PR.
        ask: unused.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    return written(hub, Write(do=Verb.ENQUEUE, number=state.pr.number))


def undraft(state: s.Plain, ask: Ask, hub: Hub) -> Outcome:
    """Mark the PR ready, then enable its auto-merge, so it merges on green.

    GitHub arms no draft and no PR it could merge now, which a draft with skipped
    checks is until its run begins: then the next parse says ``UNARMED``
    (keyword: undraft-arms, pitboss#667, #748).

    Args:
        state: the PR.
        ask: unused.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    done = written(hub, Write(do=Verb.UNDRAFT, number=state.pr.number))
    unless_mergeable(lambda: enqueue(state, ask, hub))
    return done


def update_branch(state: Branching, ask: Ask, hub: Hub) -> Outcome:
    """Merge the base into the PR's branch.

    Args:
        state: the PR.
        ask: unused.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    return written(hub, Write(do=Verb.UPDATE_BRANCH, number=state.pr.number))


def dispatch(state: s.Plain, ask: Ask, hub: Hub) -> Outcome:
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
    state: Pushing,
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
        hub,
        Write(
            do=Verb.PUSH,
            number=state.pr.number,
            branch=state.pr.branch,
            head=state.pr.head,
        ),
    )


def writes(hub: Hub, do: Verb, number: int, texts: Sequence[str]) -> Outcome:
    """Write each comment; the first that is refused or fails raises and stops it.

    Args:
        hub: the edge that writes.
        do: the action.
        number: the PR.
        texts: the comments, in order.

    Returns:
        ``Done``.
    """
    [written(hub, Write(do=do, number=number, text=t)) for t in texts]
    return Done(do=do)


def review_as(do: Verb, state: composed.Reviewable, ask: Ask, hub: Hub) -> Outcome:
    """Post the review comments of a state under one verb.

    Args:
        do: the action.
        state: the PR.
        ask: the grades and the grounds.
        hub: the edge that writes.

    Returns:
        What the writes gave.
    """
    texts = composed.each_form(ask, state)
    return writes(hub, do, state.pr.number, texts)


def review(
    state: Reviewing,
    ask: Ask,
    hub: Hub,
) -> Outcome:
    """Post a review of the head: the Plan and the Execution.

    Args:
        state: the PR.
        ask: the grades and the grounds.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    return review_as(Verb.REVIEW, state, ask, hub)


def review_plan(
    state: Reviewing,
    ask: Ask,
    hub: Hub,
) -> Outcome:
    """Post a review of the Plan of a draft, which grades no Execution.

    Args:
        state: the PR.
        ask: the grade of the Plan and the grounds.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    return review_as(Verb.REVIEW_PLAN, state, ask, hub)


def rerun(state: s.Outdated, ask: Ask, hub: Hub) -> Outcome:
    """Comment, which runs the checks that listen for comments again.

    Args:
        state: the PR.
        ask: unused.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    writes(hub, Verb.RERUN, state.pr.number, composed.rerun_texts(state))
    [
        written(hub, Write(do=Verb.RERUN_JOB, number=state.pr.number, job=j.id))
        for j in state.jobs
    ]
    return Done(do=Verb.RERUN)


def rerun_job(state: s.RecheckReady, ask: Ask, hub: Hub) -> Outcome:
    """Run the job of the failed ``check-ready`` again (keyword: check-ready).

    Args:
        state: the PR and the job.
        ask: unused.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    return written(
        hub, Write(do=Verb.RERUN_JOB, number=state.pr.number, job=state.job.id)
    )


def block(number: int, ask: Ask, hub: Hub) -> Outcome:
    """State what the PR cannot be worked on until.

    Args:
        number: the PR.
        ask: the items.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    text = composed.blocked_text(ask.on)
    return written(hub, Write(do=Verb.BLOCK, number=number, text=text))


def block_ticket(number: int, body: str, ask: Ask, hub: Hub) -> Outcome:
    """State what the ticket cannot be worked on until, in its body.

    Args:
        number: the ticket.
        body: its body as it is.
        ask: the items.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    new = composed.blocked_body(body, ask.on)
    return written(hub, Write(do=Verb.BLOCK_TICKET, number=number, body=new))


def plan_check(state: PlanChecking, ask: Ask, hub: Hub) -> Outcome:
    """Post a plan check.

    Args:
        state: the PR.
        ask: what the check says.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    text = composed.plan_check_text(ask, state)
    return written(hub, Write(do=Verb.PLAN_CHECK, number=state.pr.number, text=text))


def steps_done(state: s.RulingSteps, ask: Ask, hub: Hub) -> Outcome:
    """Say that the steps of the newest ruling are done.

    Args:
        state: the PR and the ruling's steps.
        ask: unused.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    text = composed.steps_done_text(state)
    return written(hub, Write(do=Verb.STEPS_DONE, number=state.pr.number, text=text))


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


def pr_create(state: ticket_states.TicketNeedsPr, ask: Ask, hub: Hub) -> Outcome:
    """Open a draft PR for the ticket.

    Args:
        state: the ticket.
        ask: the branch.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    w = Write(
        do=Verb.PR_CREATE, number=state.number, text=state.form.title, branch=ask.branch
    )
    return written(hub, w)


def merge_relock(state: s.Plain, ask: Ask, hub: Hub) -> Outcome:
    """Run ``bats pins-check`` on the relock's PR, then land it as its base takes it.

    A pins-check that exits non-zero stops it (``Unpinning``), so nothing is ever
    written. The write is ``ENQUEUE`` where the base keeps a merge queue, which
    refuses a merge (pitboss#709), else a merge that names the head the check read:
    GitHub refuses it (409) when the branch moved since.

    Args:
        state: the PR.
        ask: unused.
        hub: the edge that checks and writes.

    Returns:
        ``Done``.
    """
    pr = state.pr
    pins_checked(pr, hub)
    written(hub, Write(do=LANDS[state.tag], number=pr.number, head=pr.head))
    return Done(do=Verb.MERGE_RELOCK)


def gate_relock(state: s.Plain, ask: Ask, hub: Hub) -> Outcome:
    """Run ``bats pins-check`` on the relock's PR, then post the gate's review.

    The review is the comment in the gate's form that ``check-ready`` turns into the
    ``adversarial-review`` status; a pins-check that exits non-zero (``Unpinning``)
    writes none. The merge follows once the status is green.

    Args:
        state: the PR.
        ask: unused.
        hub: the edge that checks and writes.

    Returns:
        ``Done``.
    """
    pr = state.pr
    pins_checked(pr, hub)
    said = f"`bats pins-check origin/{pr.base} {pr.head}` exited zero: only pins moved."
    text = composed.gate_text(Ask(text=said, plan=kinds.Grade.APPROVED), state)
    return writes(hub, Verb.GATE_RELOCK, pr.number, [text])
