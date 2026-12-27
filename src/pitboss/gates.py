"""What the caller says of the world outside a PR: holds, pressure and the time."""

import dataclasses
import datetime
from collections.abc import Set

from .facet_types import Hold
from .kinds import EPOCH


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Gates:
    """What the caller says of the world outside the PR.

    Attributes:
        hold: whether a hold is on.
        pressure: whether the runners are under pressure.
        now: the time, which a wait is measured against (``overdue.py``); the
            earliest time there is, which no wait has outlived, when not given.
    """

    hold: bool = False
    pressure: bool = False
    now: datetime.datetime = EPOCH


def holder(labels: Set[str], gates: Gates) -> Hold:
    """Say what holds the writes of a PR.

    Args:
        labels: its labels.
        gates: holds and pressure.

    Returns:
        The first that holds: its label, the caller's hold, the runners' pressure.
    """
    held = {
        Hold.LABEL: "hold" in labels,
        Hold.HOLD: gates.hold,
        Hold.PRESSURE: gates.pressure,
    }
    return next((why for why, on in held.items() if on), Hold.NONE)
