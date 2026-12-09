"""What the caller says of the world outside a PR: holds, pressure and the time."""

import dataclasses
import datetime
from collections.abc import Set

from . import facet_types as fc
from .kinds import EPOCH


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Gates:
    """What the caller says of the world outside the PR.

    Attributes:
        hold: whether a hold is on.
        pressure: whether the runners are under pressure.
        sight: what of the PR the parser looks at (keyword: check-ready).
        now: the time, which a wait is measured against (``overdue.py``); the
            earliest time there is, which no wait has outlived, when not given.
    """

    hold: bool = False
    pressure: bool = False
    sight: fc.Sight = fc.Sight.WHOLE
    now: datetime.datetime = EPOCH


def holder(labels: Set[str], gates: Gates) -> str:
    """Say what holds the writes of a PR.

    Args:
        labels: its labels.
        gates: holds and pressure.

    Returns:
        ``hold label``, ``hold`` or empty.
    """
    held = {"hold label": "hold" in labels, "hold": gates.hold}
    return next((why for why, on in held.items() if on), "")
