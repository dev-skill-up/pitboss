"""The states of a ticket, and what a ticket says of itself."""

import dataclasses
import enum
from collections.abc import Mapping, Sequence


class Priority(enum.Enum):
    """How soon a ticket is worked.

    Attributes:
        HIGHEST: p0, first.
        HIGH: p1, after the highest.
        NORMAL: p2, after high.
        LOW: p3, after normal.
    """

    HIGHEST = enum.auto()
    HIGH = enum.auto()
    NORMAL = enum.auto()
    LOW = enum.auto()


LABELS: Mapping[Priority, str] = {
    Priority.HIGHEST: "p0",
    Priority.HIGH: "p1",
    Priority.NORMAL: "p2",
    Priority.LOW: "p3",
}


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Claim:
    """One claim of a ticket's Done-when and the command that shows it.

    Attributes:
        claim: what is true when the ticket is done.
        evidence: the command whose output shows it.
    """

    claim: str
    evidence: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class TicketForm:
    """What a ticket says of itself, in the form the parser reads back.

    Attributes:
        title: its title.
        priority: its priority label.
        body: its text before the Done-when.
        done_when: its claims.
    """

    title: str
    priority: Priority
    body: str
    done_when: Sequence[Claim]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class TicketClosed:  # noqa: SLD801
    """The ticket is closed.

    Attributes:
        number: the ticket.
    """

    number: int


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Unprioritized:  # noqa: SLD801
    """The ticket is open, no PR fixes it, and it carries no priority label.

    Only the owner sets a priority, so nothing is done about it.

    Attributes:
        number: the ticket.
    """

    number: int


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class TicketNeedsPr:
    """The ticket is open and no open PR fixes it.

    Attributes:
        number: the ticket.
        form: what it says of itself.
    """

    number: int
    form: TicketForm


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class TicketHasPr:
    """The ticket is open and an open PR fixes it.

    Attributes:
        number: the ticket.
        pull: the PR.
    """

    number: int
    pull: int
