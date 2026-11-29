"""The states of a ticket."""

import dataclasses


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class TicketClosed:
    """The ticket is closed.

    Attributes:
        number: the ticket.
    """

    number: int


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class TicketNeedsPr:
    """The ticket is open and no open PR fixes it.

    Attributes:
        number: the ticket.
        title: its title.
    """

    number: int
    title: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class TicketHasPr:
    """The ticket is open and an open PR fixes it.

    Attributes:
        number: the ticket.
        pull: the PR.
    """

    number: int
    pull: int
