"""The states of a ticket: closed, needing a PR, or having one."""

import dataclasses
import functools

from typing import ClassVar, Literal

from .kinds import Tag
from .ticketed import TicketForm


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Numbered:
    """A ticket that is closed, or open with no priority label.

    An unprioritized ticket has no PR that fixes it; only the owner sets a
    priority, so nothing is done about it.

    Attributes:
        tag: which of the two.
        number: the ticket.
    """

    tag: Literal[Tag.TICKET_CLOSED, Tag.UNPRIORITIZED]
    number: int


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class TicketNeedsPr:
    """The ticket is open and no open PR fixes it.

    Attributes:
        number: the ticket.
        form: what it says of itself.
        tag: its tag.
    """

    number: int
    form: TicketForm
    tag: ClassVar[Tag] = Tag.TICKET_NEEDS_PR


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class TicketHasPr:
    """The ticket is open and an open PR fixes it.

    Attributes:
        number: the ticket.
        pull: the PR.
        tag: its tag.
    """

    number: int
    pull: int
    tag: ClassVar[Tag] = Tag.TICKET_HAS_PR


TicketClosed = functools.partial(Numbered, tag=Tag.TICKET_CLOSED)
Unprioritized = functools.partial(Numbered, tag=Tag.UNPRIORITIZED)

TicketState = Numbered | TicketNeedsPr | TicketHasPr
