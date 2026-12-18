"""One PR in flight: a ticket waits while a PR of its repository is open (#722).

(keyword: in-flight) A repository declares it with a label of its own named
``one-pr-in-flight`` (the labels of the repository, not of a ticket). Then a ticket
that would open a PR (``TicketNeedsPr``) waits for every open PR of the repository
(``TicketBlocked``), and opens one only when none is open: bats-lang/bats had 20 or
more PRs open, each carrying a regenerated bootstrap/c, so one merge conflicted all
the others. When the labels cannot be read, only such a ticket says so, as an input
of the source ``LABELS``. Any other state is as it was.
"""

import functools
from collections.abc import Sequence

from . import handles, refusal
from .bad import Bad
from .fields import text_of
from .handles import Declared, Flight, LabelsUnread, Undeclared
from .kinds import Source, Unparseable
from .reading import joined
from .states import PullState
from .ticket_states import TicketBlocked, TicketNeedsPr, TicketState

LABEL = "one-pr-in-flight"


def flight_of(labels: str) -> Flight:
    """Decode the labels answer of a repository, once, at the edge.

    Args:
        labels: the answer of the repository's labels, every page.

    Returns:
        ``Declared`` when a label is named ``one-pr-in-flight``, ``Undeclared``
        when none is, and ``LabelsUnread`` when the answer cannot be read (a read
        gh refused, a 404 among them, or text that is no list of labels).
    """
    try:
        names = [
            text_of(Source.LABELS, x, "name") for x in joined(Source.LABELS, labels)
        ]
    except Bad as bad:
        return LabelsUnread(bad=bad)
    return Declared() if LABEL in names else Undeclared(labels=len(names))


def number_of(pull: PullState | Unparseable) -> int:
    """Name an open PR, read or not.

    Args:
        pull: its state.

    Returns:
        Its number.
    """
    return pull.number if isinstance(pull, Unparseable) else pull.pr.number


def flights(
    repo: str, pulls: Sequence[PullState | Unparseable]
) -> Sequence[handles.Ref]:
    """Name the PRs in flight: every open PR of the repository.

    Args:
        repo: ``owner/name``.
        pulls: the states of its open PRs.

    Returns:
        Each, once, in order of number.
    """
    return [handles.ticket_ref(repo, n) for n in sorted({number_of(p) for p in pulls})]


@functools.singledispatch
def instead(
    flight: Flight, number: int, waits: Sequence[handles.Ref]
) -> TicketState | Unparseable | None:
    """Say what a ticket that would open a PR is, in a repository not declared.

    Args:
        flight: the repository's flight, ``Undeclared``.
        number: the ticket.
        waits: the PRs open.

    Returns:
        ``None``: it opens a PR as it always did.
    """
    return None


@instead.register
def blocked(
    flight: Declared, number: int, waits: Sequence[handles.Ref]
) -> TicketState | Unparseable | None:
    """Hold the ticket on every PR open in a declared repository.

    Args:
        flight: the repository's flight.
        number: the ticket.
        waits: the PRs open.

    Returns:
        ``TicketBlocked`` on them when one is open, else ``None``.
    """
    return TicketBlocked(number=number, refs=waits) if waits else None


@instead.register
def unread(
    flight: LabelsUnread, number: int, waits: Sequence[handles.Ref]
) -> TicketState | Unparseable | None:
    """Say that the labels could not be read, as this ticket's problem.

    Args:
        flight: the repository's flight.
        number: the ticket.
        waits: the PRs open.

    Returns:
        The ``LABELS`` input the ticket could not be read past.
    """
    return refusal.unparseable(flight.bad, number)


def held(
    state: TicketState | None, flight: Flight, waits: Sequence[handles.Ref]
) -> TicketState | Unparseable | None:
    """Hold a ticket that would open a PR while one is in flight.

    Args:
        state: the ticket's state.
        flight: whether its repository keeps one PR in flight.
        waits: the PRs in flight.

    Returns:
        What ``instead`` says for a ticket that needs a PR, when it says one;
        otherwise the state as it was.
    """
    match state:
        case TicketNeedsPr(number=number):
            return instead(flight, number, waits) or state
        case _:
            return state
