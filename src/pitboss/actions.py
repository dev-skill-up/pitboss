"""Actions: each acts on one kind of state and does not branch.

What it would branch on is already in the state the parser gave.
"""

from collections.abc import Sequence

from . import briefs, composed, taking
from . import states as s
from . import any_state
from . import ticket_states
from .asks import Ask as Ask
from .writes import Hub as Hub
from .writes import Write as Write
from .writes import written as written
from .outcomes import Done as Done
from .outcomes import Outcome as Outcome
from .outcomes import Refused as Refused
from .outcomes import Reported as Reported
from .kinds import Action as Verb

# The states each action is written for (``dispatch`` guards them).
Branching = s.Plain | s.Behind
Pushing = s.NoSections | s.CheckRed | s.Rejected
Reviewing = composed.Reviewable
PlanChecking = s.Subjected | s.PlanRefused


def merge(state: s.Plain, ask: Ask, hub: Hub) -> Outcome:
    """Merge the PR.

    Args:
        state: the PR.
        ask: unused.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    return written(hub, Write(do=Verb.MERGE, number=state.pr.number))


def undraft(state: s.Plain, ask: Ask, hub: Hub) -> Outcome:
    """Mark the PR ready.

    Args:
        state: the PR.
        ask: unused.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    return written(hub, Write(do=Verb.UNDRAFT, number=state.pr.number))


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


def writes(hub: Hub, do: Verb, number: int, texts: Sequence[str]) -> Outcome:
    """Write each comment, and stop at the first the edge refuses or fails.

    Args:
        hub: the edge that writes.
        do: the action.
        number: the PR.
        texts: the comments, in order.

    Returns:
        ``Done`` when every comment was written, else the first ``Refused`` or
        ``Failed``.
    """
    outcomes = [written(hub, Write(do=do, number=number, text=t)) for t in texts]
    return next((o for o in outcomes if not isinstance(o, Done)), Done(do=do))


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
    text = composed.rerun_text(state)
    writes_: list[Write] = [
        *(
            [Write(do=Verb.RERUN, number=state.pr.number, text=text)]
            if state.checks
            else []
        ),
        *[
            Write(do=Verb.RERUN_JOB, number=state.pr.number, job=j.id)
            for j in state.jobs
        ],
    ]
    outcomes = [written(hub, w) for w in writes_]
    return next((o for o in outcomes if not isinstance(o, Done)), outcomes[-1])


def block(number: int, ask: Ask, hub: Hub) -> Outcome:
    """State what the PR cannot be worked on until.

    Args:
        number: the PR.
        ask: the items.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    why = taking.refusal(Verb.BLOCK, ask)
    if why:
        return Refused(do=Verb.BLOCK, why=why)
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
    why = taking.refusal(Verb.BLOCK_TICKET, ask)
    if why:
        return Refused(do=Verb.BLOCK_TICKET, why=why)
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


def report(state: any_state.State, ask: Ask, hub: Hub) -> Outcome:
    """Say the brief of the state.

    Args:
        state: the state.
        ask: unused.
        hub: unused.

    Returns:
        The brief.
    """
    return Reported(brief=briefs.brief(state))
