"""What the caller gives besides the state."""

import dataclasses
from collections.abc import Sequence

from . import handles
from . import kinds


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Ask:
    """What the caller gives besides the state.

    Attributes:
        text: a comment or the grounds of a review.
        verdict: what a plan check says, none when the caller did not say it.
        plan: the grade of a review of the Plan, none when the caller did not say it.
        execution: the grade of the Execution, none when the review does not grade it.
        branch: the branch a PR is opened from.
        ruling: what a ruling says, none when the caller did not say it.
        on: the items a PR cannot be worked on until.
        overlap_check: what a review says of a change to a published signature.
        quarantine_check: what a review says of a failing test.
        race_check: what a review says of a race.
    """

    text: str = ""
    verdict: kinds.Verdict | None = None
    plan: kinds.Grade | None = None
    execution: Sequence[kinds.Grade] = ()
    branch: str = ""
    ruling: kinds.Ruling | None = None
    on: Sequence[handles.Ref] = ()
    overlap_check: str = ""
    quarantine_check: str = ""
    race_check: str = ""


def lowest(ask: Ask) -> kinds.Grade:
    """Say the grade a review gives overall: approved only when every grade is.

    Args:
        ask: the grades.

    Returns:
        The lowest grade.
    """
    return min(g for g in (ask.plan, *ask.execution) if g is not None)
