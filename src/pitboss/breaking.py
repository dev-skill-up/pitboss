"""Actions that file tickets: the steps of a parent, and a bug in what was read."""

from . import composed
from . import ticket_states
from .asks import Ask
from .kinds import Action as Verb, Unparseable
from .refusal import described
from .outcomes import Done, Outcome
from .ticketed import LABELS, Priority, TicketForm
from .writes import Hub, Write, written


def filing(form: TicketForm) -> Write:
    """Say the write that files a ticket.

    Args:
        form: what the ticket says of itself.

    Returns:
        The write.
    """
    return Write(
        do=Verb.FILE_TICKET,
        text=form.title,
        body=composed.ticket_body(form),
        label=LABELS[form.priority],
    )


def split(state: ticket_states.TicketSplit, ask: Ask, hub: Hub) -> Outcome:
    """File a ticket for each step the parent lists, and close the parent.

    Args:
        state: the step and the parent that lists its steps.
        ask: unused.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    [written(hub, filing(form)) for form in composed.stage_tickets(state)]
    note = Write(
        do=Verb.NOTE, number=state.parent.number, text=composed.broken_into(state)
    )
    written(hub, note)
    written(hub, Write(do=Verb.CLOSE, number=state.parent.number))
    return Done(do=Verb.SPLIT)


def file_bug(state: Unparseable, ask: Ask, hub: Hub) -> Outcome:
    """File a ticket for an input the parser could not read.

    Args:
        state: the input.
        ask: unused.
        hub: the edge that writes, of pitboss's own repository.

    Returns:
        ``Done``.
    """
    return written(
        hub,
        Write(
            do=Verb.FILE_TICKET,
            text=f"parse: {state.source.name} field {state.field} could not be read",
            body=composed.bug_body(described(state)),
            label=LABELS[Priority.HIGH],
        ),
    )
