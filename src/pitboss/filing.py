"""Filing a ticket: the form is composed here and read back by ``tickets``."""

from . import composed
from .ticketed import LABELS
from . import ticketed
from .actions import Hub, Outcome, Write, written
from .kinds import Action as Verb


def file_ticket(form: ticketed.TicketForm, hub: Hub) -> Outcome:
    """File a new ticket: nothing exists yet, so there is no state.

    Args:
        form: the ticket's title, priority, text and Done-when.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    w = Write(
        do=Verb.FILE_TICKET,
        text=form.title,
        body=composed.ticket_body(form),
        label=LABELS[form.priority],
    )
    return written(hub, w)
