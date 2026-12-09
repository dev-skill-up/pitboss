"""Filing a ticket: composed here and read back by ``tickets``, and its command."""

import argparse
import functools
from collections.abc import Mapping, Sequence

from . import any_state, briefs, composed, handles, hub, outcomes, splitting, tickets
from . import ticketed
from .ticketed import LABELS
from . import actions, breaking
from .actions import Outcome, Write, written
from .kinds import Action as Verb
from .ticket_states import TicketNeedsPr, TicketSplit


@functools.singledispatch
def file_ticket(state: any_state.State, edge: actions.Hub) -> Outcome:
    """Refuse a ticket that is not one to file, such as a piece of an open item.

    Args:
        state: what the parser read of the form, a ticket with no number yet.
        edge: the edge, which is given nothing.

    Returns:
        ``Refused``, whose words are the brief of the state (``SPLIT`` for a piece).
    """
    return outcomes.Refused(do=Verb.FILE_TICKET, why=briefs.brief(state))


@file_ticket.register
def file_new(state: TicketNeedsPr, edge: actions.Hub) -> Outcome:
    """File a new ticket.

    Args:
        state: what the parser read of the form.
        edge: the edge that writes.

    Returns:
        ``Done``.
    """
    w = Write(
        do=Verb.FILE_TICKET,
        text=state.form.title,
        body=composed.ticket_body(state.form),
        label=LABELS[state.form.priority],
    )
    return written(edge, w)


@file_ticket.register
def file_split(state: TicketSplit, edge: actions.Hub) -> Outcome:
    """File each step the parent lists, and close the parent.

    Args:
        state: what the parser read of the form, a step of an open item that lists
            its steps.
        edge: the edge that writes.

    Returns:
        ``Done``.
    """
    return breaking.split(state, actions.Ask(), edge)


EDGES = {False: hub.Github, True: hub.Dry}


def answers_for(
    run: hub.Runner, form: ticketed.TicketForm, repo: str
) -> Mapping[handles.Ref, str]:
    """Read each item a new ticket says it is a piece of.

    Args:
        run: runs ``gh``.
        form: the ticket.
        repo: ``owner/name``.

    Returns:
        Each item's issue answer.
    """
    return dict(hub.items(run, splitting.parents(form.body, repo)))


def read_plans(
    run: hub.Runner, refs: Sequence[handles.Ref]
) -> Mapping[handles.Ref, str]:
    """Read the comments of each item a ticket says it is a numbered step of.

    Args:
        run: runs ``gh``.
        refs: the items.

    Returns:
        Each item's comments, as one text.
    """
    return {
        r: splitting.comments_text(said) for r, said in hub.under(run, refs, "comments")
    }


def form_of(options: argparse.Namespace) -> ticketed.TicketForm:
    """Read the ticket's form from the command line.

    Args:
        options: the command line.

    Returns:
        The form.
    """
    return ticketed.TicketForm(
        title=options.title,
        priority=tickets.PRIORITIES[options.priority],
        body=options.body,
        done_when=[ticketed.Claim(claim=c, evidence=e) for c, e in options.done_when],
    )


def file_command(options: argparse.Namespace, call: hub.Runner, git: hub.Runner) -> int:
    """File a new ticket, unless it says it is a piece of an open item.

    Args:
        options: the command line.
        call: runs ``gh``.
        git: unused.

    Returns:
        1 for a piece, else the exit status of the write.
    """
    edge: actions.Hub = EDGES[options.dry_run](_repo=options.repo, _run=call)
    form = form_of(options)
    known = handles.Known(
        answers=answers_for(call, form, options.repo),
        plans=read_plans(call, splitting.staged(form.body, options.repo)),
    )
    state = splitting.new_ticket(form, options.repo, known)
    outcome = outcomes.settled(Verb.FILE_TICKET, lambda: file_ticket(state, edge))
    print(outcome)
    return int(isinstance(outcome, outcomes.Refused))
