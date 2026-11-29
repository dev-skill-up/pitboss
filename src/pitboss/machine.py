"""The state machine: a list of rules, each saying the next action for a state.

Pure. It reads only the type of the state it is given, never a field.
"""

import dataclasses
from collections.abc import Mapping, Sequence

from . import states as s
from .states import Action as Verb


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    """The next action for a state, and the states that can follow it.

    Attributes:
        do: the action.
        then: the states the item can be in after it.
    """

    do: Verb
    then: Sequence[type]


def then_do(do: Verb, *then: type) -> Rule:
    """Make a rule.

    Args:
        do: the action.
        *then: the states that can follow.

    Returns:
        The rule.
    """
    return Rule(do=do, then=then)


WORKED = (s.Conflict, s.CheckRed, s.PlanUnchecked, s.Unreviewed)
REVIEWED = (s.Rejected, s.DraftApproved, s.DraftNeedsE2E, s.Mergeable, s.Queueable)

RULES: Mapping[type, Rule] = {
    s.Blocked: then_do(Verb.REPORT, s.Blocked),
    s.DraftPlanEdited: then_do(  # noqa: SLD801
        Verb.REVIEW_PLAN, s.Rejected, s.DraftApproved, s.DraftNeedsE2E, s.Held
    ),
    s.DraftUnreviewed: then_do(  # noqa: SLD801
        Verb.REVIEW_PLAN, s.Rejected, s.DraftApproved, s.DraftNeedsE2E, s.Held
    ),
    s.DraftReviewRefused: then_do(  # noqa: SLD801
        Verb.REVIEW_PLAN, s.Rejected, s.DraftApproved, s.DraftNeedsE2E, s.Held
    ),
    s.ReviewRefused: then_do(  # noqa: SLD801
        Verb.REVIEW, s.RejectedAgain, s.ChecksPending, *REVIEWED
    ),
    s.Ungated: then_do(Verb.REVIEW, s.ChecksPending, s.Mergeable, s.Queueable, s.Held),
    s.RulingSteps: then_do(Verb.STEPS_DONE, *WORKED),
    s.RulingOwner: then_do(Verb.REPORT, s.RulingOwner),
    s.NoSections: then_do(Verb.PUSH, s.NoSections, *WORKED),
    s.Conflict: then_do(Verb.UPDATE_BRANCH, *WORKED),
    s.Behind: then_do(Verb.UPDATE_BRANCH, *WORKED),
    s.CrossRepo: then_do(Verb.REPORT, s.CrossRepo, *WORKED),
    s.CheckRed: then_do(Verb.PUSH, *WORKED),
    s.Outdated: then_do(Verb.RERUN, s.Outdated, *WORKED),
    s.PlanUnchecked: then_do(  # noqa: SLD801
        Verb.PLAN_CHECK, s.PlanRefused, s.Unreviewed
    ),  # noqa: SLD801
    s.PlanRefused: then_do(  # noqa: SLD801
        Verb.PLAN_CHECK, s.PlanRefused, s.Unreviewed
    ),  # noqa: SLD801
    s.Unreviewed: then_do(  # noqa: SLD801
        Verb.REVIEW, s.RejectedAgain, s.ChecksPending, *REVIEWED
    ),  # noqa: SLD801
    s.PlanEdited: then_do(  # noqa: SLD801
        Verb.REVIEW, s.RejectedAgain, s.ChecksPending, *REVIEWED
    ),  # noqa: SLD801
    s.Rejected: then_do(Verb.PUSH, *WORKED),
    s.RejectedAgain: then_do(Verb.RULING, s.RulingSteps, s.RulingOwner),
    s.DraftNeedsE2E: then_do(Verb.DISPATCH, s.DraftApproved, s.DraftNeedsE2E),
    s.DraftApproved: then_do(Verb.UNDRAFT, s.ChecksPending, s.Mergeable, s.Queueable),
    s.ChecksPending: then_do(
        Verb.REPORT, s.ChecksPending, s.CheckRed, s.Mergeable, s.Queueable
    ),
    s.Mergeable: then_do(Verb.MERGE),
    s.Queueable: then_do(Verb.ENQUEUE, s.Queued),
    s.Queued: then_do(Verb.REPORT, s.Queued),
    s.Held: then_do(Verb.REPORT, s.Held),
    s.TicketClosed: then_do(Verb.REPORT, s.TicketClosed),
    s.Unprioritized: then_do(Verb.REPORT, s.Unprioritized),
    s.TicketNeedsPr: then_do(Verb.PR_CREATE, s.TicketHasPr),
    s.TicketHasPr: then_do(Verb.REPORT, s.TicketHasPr),
    s.Unparseable: then_do(Verb.REPORT, s.Unparseable),
}


def next_rule(state: s.State) -> Rule:
    """Say the next action for a state.

    Args:
        state: the state; only its type is read.

    Returns:
        Its rule.
    """
    return RULES[type(state)]
