"""Any state: of a PR, of a ticket, of an item that waited too long, or unparseable."""

import dataclasses
import datetime
from typing import ClassVar

from .kinds import Awaited, Tag, Unparseable
from .states import PullState
from .ticket_states import TicketState


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Overdue:
    """An item that waits, and has not changed for longer than its wait is bound.

    Attributes:
        was: the state it was read in, whose rule is a wait.
        on: the event that state waits on.
        until: how long it may wait.
        waited: how long since the item last changed.
        tag: its tag.
    """

    was: PullState | TicketState
    on: Awaited
    until: datetime.timedelta
    waited: datetime.timedelta
    tag: ClassVar[Tag] = Tag.OVERDUE


State = PullState | TicketState | Overdue | Unparseable


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Parsed:
    """A PR read once, for ``act`` and ``check-ready`` alike (keyword: one-parse).

    Attributes:
        state: what ``act`` and ``check-ready`` print and run.
        ready: whether ``check-ready`` passes (``verdicts.py``).
    """

    state: State
    ready: bool
