"""Pieces: a text that says it is a piece of another ticket (pitboss#569).

One task is one thing fixed, and a migration across many callers is one task. A text
that says it is a piece, a step or a part of another item is read as the state of a
piece of that item, and only the parser reads it.
"""

from collections.abc import Mapping, Sequence

from . import blocking, handles
from .ticket_states import TicketNeedsPr, TicketSplit
from .ticketed import TicketForm

PIECE = blocking.after(r"(?:piece|step|part) of")


def parents(text: str, repo: str) -> Sequence[handles.Ref]:
    """Read the items a text says it is a piece of.

    Args:
        text: a body.
        repo: ``owner/name`` for a bare ``#N``.

    Returns:
        Each item once, in the order of its address.
    """
    named = blocking.named_in(text, repo)
    return blocking.ordered(
        r
        for each in PIECE.finditer(text)
        for r in blocking.refs_in(blocking.clause_of(text, each), repo, named)
    )


def split_of(
    number: int, body: str, repo: str, answers: Mapping[handles.Ref, str]
) -> TicketSplit | None:
    """Read whether a ticket is a piece of an item that is open.

    Args:
        number: the ticket, 0 when it is not filed yet.
        body: its text.
        repo: ``owner/name`` for a bare ``#N``.
        answers: the issue answer of each item it says it is a piece of.

    Returns:
        ``TicketSplit`` with the open items, none when no item is open.
    """
    open_ones = blocking.open_among(answers, parents(body, repo))
    return TicketSplit(number=number, parents=open_ones) if open_ones else None


def new_ticket(
    form: TicketForm, repo: str, answers: Mapping[handles.Ref, str]
) -> TicketNeedsPr | TicketSplit:
    """Read a ticket that is not filed yet: its form, and what it is a piece of.

    Args:
        form: what it says of itself.
        repo: ``owner/name`` for a bare ``#N``.
        answers: the issue answer of each item it says it is a piece of.

    Returns:
        ``TicketSplit`` (number 0) when one of them is open, else ``TicketNeedsPr``.
    """
    return split_of(0, form.body, repo, answers) or TicketNeedsPr(number=0, form=form)
