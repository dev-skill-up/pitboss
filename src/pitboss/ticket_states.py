"""The states of a ticket: closed, needing a PR, or having one."""

import dataclasses
import functools

from collections.abc import Sequence
from typing import ClassVar, Literal

from .handles import Ref
from .kinds import Tag
from .ticketed import Priority, TicketForm


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Numbered:
    """A ticket that is open with no priority label, or labeled p3.

    Neither has a PR that fixes it; only the owner sets a priority, and a p3
    ticket is filed but never worked, so nothing is done about it.

    Attributes:
        tag: its tag.
        number: the ticket.
    """

    tag: Literal[Tag.UNPRIORITIZED, Tag.TICKET_LOW_PRIORITY]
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


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class TicketReopened:
    """The ticket is open again after a merged PR that fixes it (pitboss#634).

    A ticket is never reopened, so what is left of it is the owner's: closed, or
    filed as a new ticket; no PR is opened for it.

    Attributes:
        number: the ticket.
        pulls: the merged PRs whose bodies fix it.
        tag: its tag.
    """

    number: int
    pulls: Sequence[Ref]
    tag: ClassVar[Tag] = Tag.TICKET_REOPENED


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class TicketBlocked:
    """The ticket states a dependency on items that are still open.

    Attributes:
        number: the ticket.
        refs: the open items it cannot be worked on until.
        tag: its tag.
    """

    number: int
    refs: Sequence[Ref]
    tag: ClassVar[Tag] = Tag.TICKET_BLOCKED


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class TicketConditional:
    """The ticket states a dependency that names no item, so none can be read open.

    Attributes:
        number: the ticket.
        conditions: the words of each condition it states.
        tag: its tag.
    """

    number: int
    conditions: Sequence[str]
    tag: ClassVar[Tag] = Tag.TICKET_CONDITIONAL


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Stage:
    """One step an open item lists in its own text.

    Attributes:
        number: the step's number.
        text: what the item says of it.
    """

    number: int
    text: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class TicketSplit:
    """The ticket says it is a step of an open item that lists its steps.

    One task is one thing fixed, and a parent that writes its steps out is broken
    along them: each is a ticket, and the parent closes (pitboss#611).

    Attributes:
        number: the ticket, 0 for one not filed yet.
        form: what it says of itself.
        parent: the open item.
        stage: the number of the step it is.
        steps: every step the parent lists.
        priority: the priority each ticket of the steps takes.
        tag: its tag.
    """

    number: int
    form: TicketForm
    parent: Ref
    stage: int
    steps: Sequence[Stage]
    priority: Priority
    tag: ClassVar[Tag] = Tag.TICKET_SPLIT


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class TicketPiece:
    """The ticket says it is a piece of items that are still open, none listing it.

    One task is one thing fixed, so a piece is folded into its parent, not worked
    (pitboss#569).

    Attributes:
        number: the ticket, 0 for one not filed yet.
        parents: the open items it says it is a piece of.
        tag: its tag.
    """

    number: int
    parents: Sequence[Ref]
    tag: ClassVar[Tag] = Tag.TICKET_PIECE


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class TicketPressed:
    """The ticket is ready to start and the runners are under pressure.

    Local work and a worker go on; only the push, the PR, the merge and the re-run
    are held, so nothing here opens a PR.

    Attributes:
        number: the ticket.
        form: what it says of itself.
        tag: its tag.
    """

    number: int
    form: TicketForm
    tag: ClassVar[Tag] = Tag.TICKET_PRESSED


Unprioritized = functools.partial(Numbered, tag=Tag.UNPRIORITIZED)
LowPriority = functools.partial(Numbered, tag=Tag.TICKET_LOW_PRIORITY)

NUMBERED = (
    Numbered,
    TicketNeedsPr,
    TicketHasPr,
    TicketReopened,
    TicketBlocked,
    TicketConditional,
    TicketSplit,
    TicketPiece,
    TicketPressed,
)
TicketState = (
    Numbered
    | TicketNeedsPr
    | TicketHasPr
    | TicketReopened
    | TicketBlocked
    | TicketConditional
    | TicketSplit
    | TicketPiece
    | TicketPressed
)
