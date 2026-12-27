"""Which action runs on which state: each action is entered only for its own states.

The machine names the action for a state; this table checks the pair once, with
a type guard, so an action never gets a state it was not written for.
"""

from collections.abc import Callable, Mapping
from typing import TypeGuard, TypeVar

from . import actions, approvals, breaking, noting
from . import briefs, outcomes, pending, taking
from .kinds import Action as Verb, Do, Tag, Unparseable
from . import states as s
from . import any_state
from . import ticket_states

Kind = TypeVar("Kind")
Ask = actions.Ask
Hub = actions.Hub
Outcome = actions.Outcome
Act = Callable[[Verb, any_state.State, Ask, Hub], Outcome]
BRANCHING = frozenset({Tag.CONFLICT, Tag.BEHIND})
ARMING = frozenset({Tag.QUEUEABLE, Tag.UNARMED})
PUSHING = frozenset({Tag.CHECK_RED, Tag.REJECTED})
REVIEWING = frozenset(
    {Tag.UNREVIEWED, Tag.PLAN_EDITED, Tag.REVIEW_REFUSED, Tag.UNGATED}
)
PLANNING = frozenset(
    {Tag.DRAFT_UNREVIEWED, Tag.DRAFT_PLAN_EDITED, Tag.DRAFT_REVIEW_REFUSED}
)
PLAN_CHECKING = frozenset({Tag.PLAN_UNCHECKED, Tag.PLAN_REFUSED})


def only(
    kind: Callable[[any_state.State], TypeGuard[Kind]],
    act: Callable[[Kind, Ask, Hub], Outcome],
) -> Act:
    """Make an action that takes only the states ``kind`` accepts.

    Args:
        kind: the guard of the states ``act`` was written for.
        act: the action.

    Returns:
        The action, refusing a state ``kind`` rejects.
    """

    def go(do: Verb, state: any_state.State, ask: Ask, hub: Hub) -> Outcome:
        """Run ``act`` on a state of its kind, else refuse.

        Args:
            do: the action named.
            state: the state.
            ask: what the caller gives.
            hub: the edge that writes.

        Returns:
            What ``act`` did, or ``Refused``.
        """
        if kind(state):
            return act(state, ask, hub)
        return outcomes.Refused(do=do, why="the action does not take this state")

    return go


def mergeable(state: any_state.State) -> TypeGuard[s.Plain]:
    """Say whether the state is one of the kind the action takes.

    Args:
        state: the state.

    Returns:
        Whether it is.
    """
    return state.tag is Tag.MERGEABLE


def armable(state: any_state.State) -> TypeGuard[actions.Arming]:
    """Say whether the state is one of the kind the action takes.

    Args:
        state: the state.

    Returns:
        Whether it is.
    """
    return state.tag in ARMING


def draft_approved(state: any_state.State) -> TypeGuard[s.Plain]:
    """Say whether the state is one of the kind the action takes.

    Args:
        state: the state.

    Returns:
        Whether it is.
    """
    return state.tag is Tag.DRAFT_APPROVED


def conflicted(state: any_state.State) -> TypeGuard[actions.Branching]:
    """Say whether the state is one of the kind the action takes.

    Args:
        state: the state.

    Returns:
        Whether it is.
    """
    return state.tag in BRANCHING


def needs_e2e(state: any_state.State) -> TypeGuard[s.Plain]:
    """Say whether the state is one of the kind the action takes.

    Args:
        state: the state.

    Returns:
        Whether it is.
    """
    return state.tag in {Tag.DRAFT_NEEDS_E2E, Tag.NO_SECRETS}


def pushable(state: any_state.State) -> TypeGuard[actions.Pushing]:
    """Say whether the state is one of the kind the action takes.

    Args:
        state: the state.

    Returns:
        Whether it is.
    """
    return state.tag in PUSHING


def reviewable(
    state: any_state.State,
) -> TypeGuard[actions.Reviewing]:
    """Say whether the state is one of the kind the action takes.

    Args:
        state: the state.

    Returns:
        Whether it is.
    """
    return state.tag in REVIEWING


def plannable(
    state: any_state.State,
) -> TypeGuard[actions.Reviewing]:
    """Say whether the state is one of the kind the action takes.

    Args:
        state: the state.

    Returns:
        Whether it is.
    """
    return state.tag in PLANNING


def outdated(state: any_state.State) -> TypeGuard[s.Outdated]:
    """Say whether the state is one of the kind the action takes.

    Args:
        state: the state.

    Returns:
        Whether it is.
    """
    return state.tag is Tag.OUTDATED


def recheck_ready(state: any_state.State) -> TypeGuard[s.RecheckReady]:
    """Say whether the state is one of the kind the action takes.

    Args:
        state: the state.

    Returns:
        Whether it is.
    """
    return state.tag is Tag.RECHECK_READY


def plan_open(state: any_state.State) -> TypeGuard[actions.PlanChecking]:
    """Say whether the state is one of the kind the action takes.

    Args:
        state: the state.

    Returns:
        Whether it is.
    """
    return state.tag in PLAN_CHECKING


def ruling_steps(state: any_state.State) -> TypeGuard[s.RulingSteps]:
    """Say whether the state is one of the kind the action takes.

    Args:
        state: the state.

    Returns:
        Whether it is.
    """
    return state.tag is Tag.RULING_STEPS


def rejected_again(state: any_state.State) -> TypeGuard[s.RejectedAgain]:
    """Say whether the state is one of the kind the action takes.

    Args:
        state: the state.

    Returns:
        Whether it is.
    """
    return state.tag is Tag.REJECTED_AGAIN


def ticket_needs_pr(state: any_state.State) -> TypeGuard[ticket_states.TicketNeedsPr]:
    """Say whether the state is one of the kind the action takes.

    Args:
        state: the state.

    Returns:
        Whether it is.
    """
    return state.tag is Tag.TICKET_NEEDS_PR


def relocked(state: any_state.State) -> TypeGuard[s.Plain]:
    """Say whether the state is one of the kind the action takes.

    Args:
        state: the state.

    Returns:
        Whether it is.
    """
    return state.tag in actions.LANDS


def relock_ungated(state: any_state.State) -> TypeGuard[s.Plain]:
    """Say whether the state is a relock whose gate has not approved the head.

    Args:
        state: the state.

    Returns:
        Whether it is.
    """
    return state.tag is Tag.RELOCK_UNGATED


def splitting(state: any_state.State) -> TypeGuard[ticket_states.TicketSplit]:
    """Say whether the state is one of the kind the action takes.

    Args:
        state: the state.

    Returns:
        Whether it is.
    """
    return state.tag is Tag.TICKET_SPLIT


def lapsed(state: any_state.State) -> TypeGuard[any_state.Overdue]:
    """Say whether the state is one of the kind the action takes.

    Args:
        state: the state.

    Returns:
        Whether it is.
    """
    return state.tag is Tag.OVERDUE


def unreadable(state: any_state.State) -> TypeGuard[Unparseable]:
    """Say whether the state is one of the kind the action takes.

    Args:
        state: the state.

    Returns:
        Whether it is.
    """
    return state.tag is Tag.UNPARSEABLE


def refused_read(state: any_state.State) -> TypeGuard[Unparseable]:
    """Say whether the state is one of the kind the action takes.

    Args:
        state: the state.

    Returns:
        Whether it is.
    """
    return state.tag is Tag.UNREAD


def anything(state: any_state.State) -> TypeGuard[any_state.State]:
    """Accept every state.

    Args:
        state: the state.

    Returns:
        ``True``.
    """
    return isinstance(state, object)


ACTIONS: Mapping[Verb, Act] = {
    Verb.ENQUEUE: only(armable, actions.enqueue),
    Verb.MERGE: only(mergeable, actions.merge),
    Verb.MERGE_RELOCK: only(relocked, actions.merge_relock),
    Verb.GATE_RELOCK: only(relock_ungated, actions.gate_relock),
    Verb.SPLIT: only(splitting, breaking.split),
    Verb.IMPOSSIBLE: only(anything, noting.impossible),
    Verb.STALLED: only(lapsed, noting.stalled),
    Verb.FILE_BUG: only(unreadable, breaking.file_bug),
    Verb.READ_REFUSED: only(refused_read, noting.read_refused),
    Verb.UNDRAFT: only(draft_approved, actions.undraft),
    Verb.UPDATE_BRANCH: only(conflicted, actions.update_branch),
    Verb.DISPATCH: only(needs_e2e, actions.dispatch),
    Verb.PUSH: only(pushable, actions.push),
    Verb.REVIEW: only(reviewable, approvals.unmarked(Verb.REVIEW, actions.review)),
    Verb.REVIEW_PLAN: only(
        plannable, approvals.unmarked(Verb.REVIEW_PLAN, actions.review_plan)
    ),
    Verb.RERUN: only(outdated, actions.rerun),
    Verb.RERUN_JOB: only(recheck_ready, actions.rerun_job),
    Verb.PLAN_CHECK: only(
        plan_open, approvals.unmarked(Verb.PLAN_CHECK, actions.plan_check)
    ),
    Verb.STEPS_DONE: only(ruling_steps, actions.steps_done),
    Verb.RULING: only(rejected_again, actions.ruling),
    Verb.PR_CREATE: only(ticket_needs_pr, actions.pr_create),
}


def acted(
    do: Verb, state: any_state.State, ask: actions.Ask, hub: actions.Hub
) -> actions.Outcome:
    """Run an action, unless the caller gave what it does not take or lacks.

    Args:
        do: the action.
        state: the state.
        ask: what the caller gives.
        hub: the edge that writes.

    Returns:
        What happened; ``Refused`` when the caller gave what ``do`` does not take.
    """
    why = taking.refusal(do, ask)
    if why:
        return outcomes.Refused(do=do, why=why)
    return outcomes.settled(do, lambda: ACTIONS[do](do, state, ask, hub))


def run(
    do: Do, state: any_state.State, ask: actions.Ask, hub: actions.Hub
) -> actions.Outcome:
    """Run what the machine named, on the state it named it for.

    Args:
        do: the action, or the wait, the owner or nothing pending.
        state: the state.
        ask: what the caller gives.
        hub: the edge that writes.

    Returns:
        What happened; ``Refused`` when the caller gave what ``do`` does not take.
    """
    return pending.run(
        do, lambda v: acted(v, state, ask, hub), lambda: briefs.brief(state)
    )
