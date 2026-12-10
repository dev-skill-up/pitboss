"""Whether the plan check of a draft waits for the run of its head (pitboss#604).

The stages that CI decides come before the plan check: a check that fails makes
the next step its fix, which may change the Plan. A stale failure is only run
again, so it comes after the plan check and the review (``outdated.py``). A draft
runs only its own checks, so its plan check waits until none of them is running.
The plan check of a ready PR is what its required ``check-ready`` reads while its
CI runs (``sights.py``), so it does not wait; nor does ``check-ready`` itself,
which reads a PR ``WITHOUT_CI``.
"""

from collections.abc import Sequence

from . import facet_types as ft
from .handles import Handle
from .kinds import Tag
from .lights import GATES, Light
from .states import ChecksPending

HeadChecks = Sequence[tuple[str, Light]]


def running_of(lights: HeadChecks) -> Sequence[str]:
    """Read the checks of the head still running, the gate's status aside.

    The gate's status is ended by a review, which comes after the plan check, so
    it is never waited for here.

    Args:
        lights: each check of the head and what it says.

    Returns:
        Their names.
    """
    return [n for n, x in lights if x is Light.PENDING and n not in GATES]


def plan_wait_of(lights: HeadChecks, draft: bool, sight: ft.Sight) -> ft.PlanWait:
    """Read whether the plan check of the PR waits for the run of its head.

    Args:
        lights: each check of the head and what it says.
        draft: whether the PR is a draft.
        sight: what of the PR is looked at.

    Returns:
        ``RUN`` for a draft, read whole, with a check of its head running.
    """
    waits = draft and sight is ft.Sight.WHOLE and bool(running_of(lights))
    return ft.PlanWait.RUN if waits else ft.PlanWait.NONE


def draft_running(pr: Handle, lights: HeadChecks) -> ChecksPending:
    """Name the state of a draft whose plan check waits for the run of its head.

    Args:
        pr: the draft.
        lights: each check of its head and what it says.

    Returns:
        ``DRAFT_CHECKS_PENDING`` with the checks still running.
    """
    return ChecksPending(
        pr=pr, pending=running_of(lights), tag=Tag.DRAFT_CHECKS_PENDING
    )
