"""What the caller gives besides the state."""

import dataclasses
import enum
from collections.abc import Sequence

from . import handles
from . import kinds


class Verdict(enum.Enum):
    """What a plan check says.

    Attributes:
        OK: the Plan passed.
        REFUSED: the Plan was refused.
    """

    OK = enum.auto()
    REFUSED = enum.auto()


class Ruling(enum.Enum):
    """What a ruling says.

    Attributes:
        STEPS: the worker does the steps.
        ESCALATE: the owner decides.
    """

    STEPS = enum.auto()
    ESCALATE = enum.auto()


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
    verdict: Verdict | None = None
    plan: kinds.Grade | None = None
    execution: Sequence[kinds.Grade] = ()
    branch: str = ""
    ruling: Ruling | None = None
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
