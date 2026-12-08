"""The state machine: a list of rules, each saying the next action for a state.

Pure. It reads only the tag of the state it is given, never a field.
"""

import dataclasses
from collections.abc import Mapping, Sequence

from . import any_state, branch_states, pressure_states, recheck_states, unstarted
from .kinds import Action as Verb, Tag


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    """The next action for a state, and the tags that can follow it.

    Attributes:
        do: the action.
        then: the states the item can be in after it.
    """

    do: Verb
    then: Sequence[Tag]


def then_do(do: Verb, *then: Tag) -> Rule:
    """Make a rule.

    Args:
        do: the action.
        *then: the tags that can follow.

    Returns:
        The rule.
    """
    return Rule(do=do, then=then)


WORKED = (Tag.CONFLICT, Tag.CHECK_RED, Tag.PLAN_UNCHECKED, Tag.UNREVIEWED)
REVIEWED = (
    Tag.REJECTED,
    Tag.DRAFT_APPROVED,
    Tag.DRAFT_NEEDS_E2E,
    Tag.MERGEABLE,
    Tag.QUEUEABLE,
)

PLAN_REVIEW = then_do(
    Verb.REVIEW_PLAN, Tag.REJECTED, Tag.DRAFT_APPROVED, Tag.DRAFT_NEEDS_E2E, Tag.HELD
)
REVIEW = then_do(Verb.REVIEW, Tag.REJECTED_AGAIN, Tag.CHECKS_PENDING, *REVIEWED)
PLAN_CHECK = then_do(Verb.PLAN_CHECK, Tag.PLAN_REFUSED, Tag.UNREVIEWED)

RULES: Mapping[Tag, Rule] = {
    Tag.BLOCKED: then_do(Verb.REPORT, Tag.BLOCKED),
    Tag.DRAFT_PLAN_EDITED: PLAN_REVIEW,
    Tag.DRAFT_UNREVIEWED: PLAN_REVIEW,
    Tag.DRAFT_REVIEW_REFUSED: PLAN_REVIEW,
    Tag.REVIEW_REFUSED: REVIEW,
    Tag.UNGATED: then_do(
        Verb.REVIEW, Tag.CHECKS_PENDING, Tag.MERGEABLE, Tag.QUEUEABLE, Tag.HELD
    ),
    Tag.RULING_STEPS: then_do(Verb.STEPS_DONE, *WORKED),
    Tag.RULING_OWNER: then_do(Verb.REPORT, Tag.RULING_OWNER),
    Tag.NO_SECTIONS: then_do(Verb.PUSH, Tag.NO_SECTIONS, *WORKED),
    Tag.RELOCK: then_do(Verb.REPORT, Tag.RELOCK),
    Tag.CONFLICT: then_do(Verb.UPDATE_BRANCH, *WORKED),
    Tag.BEHIND: then_do(Verb.UPDATE_BRANCH, *WORKED),
    Tag.CROSS_REPO: then_do(Verb.REPORT, Tag.CROSS_REPO, *WORKED),
    Tag.NO_SECRETS: then_do(Verb.DISPATCH, Tag.NO_SECRETS, Tag.CHECKS_PENDING, *WORKED),
    Tag.CHECK_RED: then_do(Verb.PUSH, *WORKED),
    Tag.OUTDATED: then_do(Verb.RERUN, Tag.OUTDATED, *WORKED),
    Tag.PLAN_UNCHECKED: PLAN_CHECK,
    Tag.PLAN_REFUSED: PLAN_CHECK,
    Tag.UNREVIEWED: REVIEW,
    Tag.PLAN_EDITED: REVIEW,
    Tag.REJECTED: then_do(Verb.PUSH, *WORKED),
    Tag.REJECTED_AGAIN: then_do(Verb.RULING, Tag.RULING_STEPS, Tag.RULING_OWNER),
    Tag.DRAFT_NEEDS_E2E: then_do(
        Verb.DISPATCH, Tag.DRAFT_APPROVED, Tag.DRAFT_NEEDS_E2E
    ),
    Tag.DRAFT_APPROVED: then_do(
        Verb.UNDRAFT, Tag.CHECKS_PENDING, Tag.MERGEABLE, Tag.QUEUEABLE
    ),
    Tag.CHECKS_PENDING: then_do(
        Verb.REPORT, Tag.CHECKS_PENDING, Tag.CHECK_RED, Tag.MERGEABLE, Tag.QUEUEABLE
    ),
    # keyword: check-ready
    Tag.RECHECK_READY: then_do(
        Verb.RERUN_JOB,
        Tag.RECHECK_READY,
        Tag.CHECKS_PENDING,
        Tag.MERGEABLE,
        Tag.QUEUEABLE,
        Tag.QUEUED,
        Tag.CHECK_RED,
    ),
    Tag.MERGEABLE: then_do(Verb.MERGE),
    Tag.QUEUEABLE: then_do(Verb.ENQUEUE, Tag.QUEUED),
    Tag.QUEUED: then_do(Verb.REPORT, Tag.QUEUED),
    Tag.HELD: then_do(Verb.REPORT, Tag.HELD),
    Tag.TICKET_CLOSED: then_do(Verb.REPORT, Tag.TICKET_CLOSED),
    Tag.UNPRIORITIZED: then_do(Verb.REPORT, Tag.UNPRIORITIZED),
    Tag.TICKET_NEEDS_PR: then_do(Verb.PR_CREATE, Tag.TICKET_HAS_PR),
    Tag.TICKET_HAS_PR: then_do(Verb.REPORT, Tag.TICKET_HAS_PR),
    Tag.TICKET_CONDITIONAL: then_do(Verb.REPORT, Tag.TICKET_CONDITIONAL),
    Tag.TICKET_SPLIT: then_do(Verb.REPORT, Tag.TICKET_SPLIT),
    Tag.TICKET_PRESSED: then_do(Verb.REPORT, Tag.TICKET_PRESSED),
    Tag.TICKET_BLOCKED: then_do(Verb.REPORT, Tag.TICKET_BLOCKED, Tag.TICKET_NEEDS_PR),
    Tag.BRANCH_STALE: then_do(Verb.DELETE_BRANCH),
    Tag.BRANCH_KEPT: then_do(Verb.REPORT, Tag.BRANCH_KEPT),
    Tag.PRESSURE_CLEAR: then_do(Verb.REPORT, Tag.PRESSURE_CLEAR),
    Tag.PRESSURE_QUEUE: then_do(Verb.REPORT, Tag.PRESSURE_QUEUE),
    Tag.PRESSURE_BACKLOG: then_do(Verb.REPORT, Tag.PRESSURE_BACKLOG),
    # A run GitHub never started (keyword: never-started) leaves by a new head or a
    # cancel; it is reported, and nothing of PRESSURE_HOLDS waits for it.
    Tag.RUN_WAITING: then_do(Verb.REPORT, Tag.RUN_WAITING, Tag.RUN_NEVER_STARTED),
    Tag.RUN_NEVER_STARTED: then_do(Verb.REPORT, Tag.RUN_NEVER_STARTED),
    Tag.RECHECK_FINISHED: then_do(Verb.RERUN_JOB, Tag.RECHECK_RUNNING),
    Tag.RECHECK_RUNNING: then_do(Verb.REPORT, Tag.RECHECK_RUNNING),
    Tag.RECHECK_MISSING: then_do(Verb.REPORT, Tag.RECHECK_MISSING),
    # pitboss#614, keyword: check-ready
    Tag.RECHECK_SKIPPED: then_do(Verb.REPORT, Tag.RECHECK_SKIPPED),
    Tag.UNPARSEABLE: then_do(Verb.REPORT, Tag.UNPARSEABLE),
}

# The merge gate (keyword: check-ready): whether a PR's state, read without its CI,
# may merge: plan-checked, reviewed, approved and through the gate (the states the
# parser reaches at CHECKED), or the daily relock's PR. Every state the parser gives
# a PR has a row. A change of the rule is a change of this table.
MERGE_READY: Mapping[Tag, bool] = {
    Tag.BLOCKED: False,
    Tag.RULING_STEPS: False,
    Tag.RULING_OWNER: False,
    Tag.NO_SECTIONS: False,
    Tag.CONFLICT: False,
    Tag.BEHIND: False,
    Tag.CROSS_REPO: False,
    Tag.NO_SECRETS: False,
    Tag.CHECK_RED: False,
    Tag.OUTDATED: False,
    Tag.REVIEW_REFUSED: False,
    Tag.DRAFT_REVIEW_REFUSED: False,
    Tag.PLAN_UNCHECKED: False,
    Tag.PLAN_REFUSED: False,
    Tag.UNREVIEWED: False,
    Tag.DRAFT_UNREVIEWED: False,
    Tag.PLAN_EDITED: False,
    Tag.DRAFT_PLAN_EDITED: False,
    Tag.REJECTED: False,
    Tag.REJECTED_AGAIN: False,
    Tag.DRAFT_NEEDS_E2E: False,
    Tag.DRAFT_APPROVED: False,
    Tag.UNGATED: False,
    Tag.HELD: False,
    Tag.RELOCK: True,
    Tag.CHECKS_PENDING: True,
    Tag.RECHECK_READY: True,
    Tag.MERGEABLE: True,
    Tag.QUEUEABLE: True,
    Tag.QUEUED: True,
    Tag.UNPARSEABLE: False,
}


def merge_ready(state: any_state.State) -> bool:
    """Say whether a PR's state may merge, its CI aside.

    Args:
        state: the state; only its tag is read.

    Returns:
        Whether it may.
    """
    return MERGE_READY[state.tag]


# Runner pressure (keyword: runner-pressure): which states of the runners hold the
# writes below. A change of the rule is a change of this table.
PRESSING: Mapping[Tag, bool] = {
    Tag.PRESSURE_CLEAR: False,
    Tag.PRESSURE_QUEUE: True,
    Tag.PRESSURE_BACKLOG: True,
    Tag.UNPARSEABLE: False,
}
PRESSURE_HOLDS = frozenset(
    {
        Verb.PUSH,
        Verb.PR_CREATE,
        Verb.MERGE,
        Verb.ENQUEUE,
        Verb.RERUN,
        Verb.RERUN_JOB,
        Verb.DISPATCH,
    }
)


def presses(state: pressure_states.Pressure) -> bool:
    """Say whether the state of the runners holds the writes of ``PRESSURE_HOLDS``.

    Args:
        state: the state; only its tag is read.

    Returns:
        Whether it does.
    """
    return PRESSING[state.tag]


def next_rule(
    state: (
        any_state.State
        | branch_states.Branch
        | pressure_states.Pressure
        | unstarted.Run
        | recheck_states.Recheck
    ),
) -> Rule:
    """Say the next action for a state.

    Args:
        state: the state; only its tag is read.

    Returns:
        Its rule.
    """
    return RULES[state.tag]
