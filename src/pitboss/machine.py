"""The state machine: a list of rules, each saying the next action for a state.

Pure. It reads only the tag of the state it is given, never a field.
"""

import dataclasses
import datetime
from collections.abc import Mapping, Sequence
from typing import Protocol

from . import kinds
from .kinds import Action as Verb, Awaited, Do, Tag

RULES_OF_THE_SWEEP = (
    "https://github.com/dev-skill-up/pitboss/blob/"
    "e4776ccc79111a71351d8b58e90011a3c015e20c/"
    "plugins/pitboss/skills/sweep/references/rules.md"
)


class Tagged(Protocol):
    """What the machine reads of a state: its tag."""

    @property
    def tag(self) -> Tag:
        """Say which state it is.

        Returns:
            Its tag.
        """


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    """The next step for a state, and the tags that can follow it.

    Attributes:
        do: the action, the wait or the owner.
        then: the states the item can be in after it.
    """

    do: Do
    then: Sequence[Tag]


def then_do(do: Do, *then: Tag) -> Rule:
    """Make a rule.

    Args:
        do: the action, the wait or the owner.
        *then: the tags that can follow.

    Returns:
        The rule.
    """
    return Rule(do=do, then=then)


def waits(on: Awaited, hours: float, *then: Tag) -> Rule:
    """Make the rule of a state that waits.

    Args:
        on: the event.
        hours: its bound, in hours.
        *then: the tags that can follow.

    Returns:
        The rule.
    """
    return Rule(do=kinds.Wait(on=on, until=datetime.timedelta(hours=hours)), then=then)


def owned(anchor: str, *then: Tag, paused: bool = True) -> Rule:
    """Make the rule of a state only the owner can act on.

    Args:
        anchor: the lines of the sweep rules that hold the owner's ruling.
        *then: the tags that can follow.
        paused: whether it waits on the owner; a ruling already made does not.

    Returns:
        The rule.
    """
    ruling = f"{RULES_OF_THE_SWEEP}#{anchor}"
    return Rule(do=kinds.Owner(ruling=ruling, paused=paused), then=then)


WORKED = (Tag.CONFLICT, Tag.CHECK_RED, Tag.PLAN_UNCHECKED, Tag.UNREVIEWED)
REVIEWED = (
    Tag.REJECTED,
    Tag.DRAFT_APPROVED,
    Tag.DRAFT_NEEDS_E2E,
    Tag.MERGEABLE,
    Tag.QUEUEABLE,
)

# pitboss#662: a stale failure is run again after the plan check and the review.
PLAN_REVIEW = then_do(
    Verb.REVIEW_PLAN,
    Tag.REJECTED,
    Tag.DRAFT_APPROVED,
    Tag.DRAFT_NEEDS_E2E,
    Tag.HELD,
    Tag.OUTDATED,
)
REVIEW = then_do(
    Verb.REVIEW, Tag.REJECTED_AGAIN, Tag.CHECKS_PENDING, *REVIEWED, Tag.OUTDATED
)
PLAN_CHECK = then_do(Verb.PLAN_CHECK, Tag.PLAN_REFUSED, Tag.UNREVIEWED, Tag.OUTDATED)

# How long a state may wait for its event before it is read again as OVERDUE (hours).
CHECK_RUN_HOURS = QUEUE_HOURS = WORKFLOW_RUN_HOURS = BODY_EDIT_HOURS = 3
RUNNER_HOURS = 2
NEW_HEAD_HOURS = 24
OTHER_REPOSITORY_HOURS = 72
PULL_HOURS = HOLD_HOURS = 24 * 7
ITEMS_HOURS = 24 * 14

# The owner's rulings, by the lines of the sweep rules that hold them.
ESCALATED = "L751-L758"
PRIORITY = "L186-L189"
NOT_WORKED = "L184-L189"
BLOCKED_TICKET = "L235-L246"
SPLIT_ONLY = "L190-L195"
PAUSED = "L328-L333"

RULES: Mapping[Tag, Rule] = {
    Tag.BLOCKED: waits(Awaited.ITEMS, ITEMS_HOURS, Tag.BLOCKED),
    Tag.DRAFT_PLAN_EDITED: PLAN_REVIEW,
    Tag.DRAFT_UNREVIEWED: PLAN_REVIEW,
    Tag.DRAFT_REVIEW_REFUSED: PLAN_REVIEW,
    Tag.REVIEW_REFUSED: REVIEW,
    Tag.UNGATED: then_do(
        Verb.REVIEW, Tag.CHECKS_PENDING, Tag.MERGEABLE, Tag.QUEUEABLE, Tag.HELD
    ),
    Tag.RULING_STEPS: then_do(Verb.STEPS_DONE, *WORKED),
    Tag.RULING_OWNER: owned(ESCALATED, Tag.RULING_OWNER),
    # pitboss#694: a push cannot add a section to a body; the agent edits it. The event
    # is read from the body itself (the next parse); past the bound it is OVERDUE.
    Tag.NO_SECTIONS: waits(
        Awaited.BODY_EDIT, BODY_EDIT_HOURS, Tag.NO_SECTIONS, *WORKED
    ),
    Tag.RELOCK: then_do(Verb.MERGE_RELOCK),
    Tag.RELOCK_QUEUEABLE: then_do(Verb.MERGE_RELOCK, Tag.QUEUED),
    Tag.RELOCK_UNGATED: then_do(Verb.GATE_RELOCK),
    # pitboss#702: only the relock's next run, not a merge or a push, moves its head.
    Tag.RELOCK_RED: waits(
        Awaited.NEW_HEAD,
        NEW_HEAD_HOURS,
        Tag.RELOCK_RED,
        Tag.CHECKS_PENDING,
        Tag.RELOCK,
        Tag.RELOCK_QUEUEABLE,
        Tag.RELOCK_UNGATED,
    ),
    Tag.CONFLICT: then_do(Verb.UPDATE_BRANCH, *WORKED),
    Tag.BEHIND: then_do(Verb.UPDATE_BRANCH, *WORKED),
    Tag.CROSS_REPO: waits(
        Awaited.OTHER_REPOSITORY, OTHER_REPOSITORY_HOURS, Tag.CROSS_REPO, *WORKED
    ),
    Tag.NO_SECRETS: then_do(Verb.DISPATCH, Tag.NO_SECRETS, Tag.CHECKS_PENDING, *WORKED),
    Tag.CHECK_RED: then_do(Verb.PUSH, *WORKED),
    Tag.OUTDATED: then_do(Verb.RERUN, Tag.OUTDATED, *WORKED),
    # pitboss#681: a push cannot fix a body; the lint runs again on the edited body.
    Tag.BODY_REFUSED: waits(
        Awaited.CHECK_RUN, CHECK_RUN_HOURS, Tag.BODY_REFUSED, *WORKED, Tag.PLAN_REFUSED
    ),
    # A draft waits for its run (#604), an approved one for its dispatched run (#767).
    Tag.DRAFT_CHECKS_PENDING: waits(
        Awaited.CHECK_RUN,
        CHECK_RUN_HOURS,
        Tag.DRAFT_CHECKS_PENDING,
        Tag.CROSS_REPO,
        Tag.NO_SECRETS,
        Tag.OUTDATED,
        Tag.DRAFT_REVIEW_REFUSED,
        *WORKED,
        Tag.PLAN_REFUSED,
        Tag.DRAFT_APPROVED,
        Tag.DRAFT_NEEDS_E2E,
    ),
    Tag.PLAN_UNCHECKED: PLAN_CHECK,
    Tag.PLAN_REFUSED: PLAN_CHECK,
    Tag.UNREVIEWED: REVIEW,
    Tag.PLAN_EDITED: REVIEW,
    Tag.REJECTED: then_do(Verb.PUSH, *WORKED),
    Tag.REJECTED_AGAIN: then_do(Verb.RULING, Tag.RULING_STEPS, Tag.RULING_OWNER),
    Tag.REJECTED_AFTER_RULING: owned(PAUSED, Tag.REJECTED_AFTER_RULING),
    Tag.DRAFT_NEEDS_E2E: then_do(
        Verb.DISPATCH, Tag.DRAFT_APPROVED, Tag.DRAFT_NEEDS_E2E, Tag.DRAFT_CHECKS_PENDING
    ),
    Tag.DRAFT_APPROVED: then_do(
        Verb.UNDRAFT, Tag.UNARMED, Tag.CHECKS_PENDING, Tag.MERGEABLE, Tag.QUEUEABLE
    ),
    # keyword: undraft-arms, pitboss#748
    Tag.UNARMED: then_do(Verb.ENQUEUE, Tag.CHECKS_PENDING),
    Tag.CHECKS_PENDING: waits(
        Awaited.CHECK_RUN,
        CHECK_RUN_HOURS,
        Tag.CHECKS_PENDING,
        Tag.CHECK_RED,
        Tag.MERGEABLE,
        Tag.QUEUEABLE,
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
    Tag.QUEUED: waits(Awaited.MERGE_QUEUE, QUEUE_HOURS, Tag.QUEUED),
    Tag.HELD: waits(Awaited.HOLD, HOLD_HOURS, Tag.HELD),
    Tag.PULL_MERGED: then_do(kinds.Ended.NONE),
    Tag.PULL_CLOSED: then_do(kinds.Ended.NONE),
    Tag.UNPRIORITIZED: owned(PRIORITY, Tag.UNPRIORITIZED),
    Tag.TICKET_LOW_PRIORITY: owned(NOT_WORKED, Tag.TICKET_LOW_PRIORITY, paused=False),
    Tag.TICKET_NEEDS_PR: then_do(Verb.PR_CREATE, Tag.TICKET_HAS_PR),
    Tag.TICKET_HAS_PR: waits(Awaited.PULL, PULL_HOURS, Tag.TICKET_HAS_PR),
    # pitboss#634: a ticket is never reopened, so what is left of it is the owner's.
    Tag.TICKET_REOPENED: owned(SPLIT_ONLY, Tag.TICKET_REOPENED),
    Tag.TICKET_CONDITIONAL: owned(BLOCKED_TICKET, Tag.TICKET_CONDITIONAL),
    Tag.TICKET_SPLIT: then_do(Verb.SPLIT),
    Tag.TICKET_PIECE: owned(SPLIT_ONLY, Tag.TICKET_PIECE),
    Tag.TICKET_PRESSED: waits(Awaited.RUNNERS, RUNNER_HOURS, Tag.TICKET_PRESSED),
    Tag.TICKET_BLOCKED: waits(
        Awaited.ITEMS, ITEMS_HOURS, Tag.TICKET_BLOCKED, Tag.TICKET_NEEDS_PR
    ),
    Tag.BRANCH_STALE: then_do(Verb.DELETE_BRANCH),
    Tag.WORKTREE_STALE: then_do(Verb.REMOVE_WORKTREE),
    # pitboss#712, keyword: idle-slot: a free slot takes the head of next at once.
    Tag.SLOT_IDLE: then_do(Verb.ASSIGN),
    Tag.PRESSURE_QUEUE: waits(Awaited.RUNNERS, RUNNER_HOURS, Tag.PRESSURE_QUEUE),
    Tag.PRESSURE_BACKLOG: waits(Awaited.RUNNERS, RUNNER_HOURS, Tag.PRESSURE_BACKLOG),
    # A run GitHub never started (keyword: never-started) leaves by a new head or a
    # cancel; nothing of PRESSURE_HOLDS waits for it.
    Tag.RUN_WAITING: waits(
        Awaited.RUNNERS, RUNNER_HOURS, Tag.RUN_WAITING, Tag.RUN_NEVER_STARTED
    ),
    Tag.RUN_NEVER_STARTED: waits(
        Awaited.NEW_HEAD, NEW_HEAD_HOURS, Tag.RUN_NEVER_STARTED
    ),
    Tag.RECHECK_FINISHED: then_do(Verb.RERUN_JOB, Tag.RECHECK_RUNNING),
    Tag.RECHECK_RUNNING: waits(
        Awaited.WORKFLOW_RUN, WORKFLOW_RUN_HOURS, Tag.RECHECK_RUNNING
    ),
    # pitboss#595: of a PR too, a required check with no run at its head.
    Tag.RECHECK_MISSING: waits(
        Awaited.WORKFLOW_RUN,
        WORKFLOW_RUN_HOURS,
        Tag.RECHECK_MISSING,
        Tag.RECHECK_RUNNING,
        Tag.CHECKS_PENDING,
        Tag.CHECK_RED,
        Tag.MERGEABLE,
        Tag.QUEUEABLE,
        Tag.QUEUED,
    ),
    # pitboss#607: a run that passed is not run again.
    Tag.RECHECK_PASSED: waits(Awaited.NEW_HEAD, NEW_HEAD_HOURS, Tag.RECHECK_PASSED),
    # pitboss#614, keyword: check-ready
    Tag.RECHECK_SKIPPED: waits(Awaited.NEW_HEAD, NEW_HEAD_HOURS, Tag.RECHECK_SKIPPED),
    Tag.OVERDUE: then_do(Verb.STALLED, Tag.OVERDUE),
    Tag.UNPARSEABLE: then_do(Verb.FILE_BUG, Tag.UNPARSEABLE),
    # pitboss#690: a read gh refused is no parse bug.
    Tag.UNREAD: then_do(Verb.READ_REFUSED, Tag.UNREAD),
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
    Tag.BODY_REFUSED: False,
    Tag.OUTDATED: False,
    Tag.REVIEW_REFUSED: False,
    Tag.DRAFT_REVIEW_REFUSED: False,
    Tag.PLAN_UNCHECKED: False,
    Tag.PLAN_REFUSED: False,
    Tag.DRAFT_CHECKS_PENDING: False,
    Tag.UNREVIEWED: False,
    Tag.DRAFT_UNREVIEWED: False,
    Tag.PLAN_EDITED: False,
    Tag.DRAFT_PLAN_EDITED: False,
    Tag.REJECTED: False,
    Tag.REJECTED_AGAIN: False,
    Tag.REJECTED_AFTER_RULING: False,
    Tag.DRAFT_NEEDS_E2E: False,
    Tag.DRAFT_APPROVED: False,
    Tag.UNGATED: False,
    Tag.HELD: False,
    Tag.RELOCK: True,
    Tag.RELOCK_QUEUEABLE: True,
    Tag.RELOCK_UNGATED: False,
    Tag.RELOCK_RED: False,
    Tag.CHECKS_PENDING: True,
    Tag.UNARMED: True,
    Tag.RECHECK_MISSING: True,
    Tag.RECHECK_READY: True,
    Tag.MERGEABLE: True,
    Tag.QUEUEABLE: True,
    Tag.QUEUED: True,
    Tag.PULL_MERGED: False,
    Tag.PULL_CLOSED: False,
    Tag.UNPARSEABLE: False,
    Tag.UNREAD: False,
}


def merge_ready(state: Tagged) -> bool:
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
    Tag.PRESSURE_QUEUE: True,
    Tag.PRESSURE_BACKLOG: True,
    Tag.UNPARSEABLE: False,
    Tag.UNREAD: False,
}
PRESSURE_HOLDS = frozenset(
    {
        Verb.PUSH,
        Verb.PR_CREATE,
        Verb.MERGE,
        Verb.MERGE_RELOCK,
        Verb.GATE_RELOCK,
        Verb.ENQUEUE,
        Verb.RERUN,
        Verb.RERUN_JOB,
        Verb.DISPATCH,
    }
)


# An idle slot's head is a worker's action, never a note (keyword: idle-slot).
NOTES = frozenset({Verb.STALLED, Verb.READ_REFUSED})


def presses(state: Tagged | None) -> bool:
    """Say whether the state of the runners holds the writes of ``PRESSURE_HOLDS``.

    Args:
        state: the state, none when nothing waits; only its tag is read.

    Returns:
        Whether it does.
    """
    return state is not None and PRESSING[state.tag]


def ruling_of(state: Tagged) -> str:
    """Say the ruling a state cites when only the owner can act on it.

    Args:
        state: the state; only its tag is read.

    Returns:
        The link to the ruling, empty for a state that is not the owner's.
    """
    match RULES[state.tag].do:
        case kinds.Owner(ruling=ruling):
            return ruling
        case _:
            return ""


def next_rule(state: Tagged) -> Rule:
    """Say the next action for a state.

    Args:
        state: the state; only its tag is read.

    Returns:
        Its rule.
    """
    return RULES[state.tag]
