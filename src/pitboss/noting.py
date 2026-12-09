"""Actions that comment on an item: say a brief, an owner's ruling or a stall."""

from . import any_state, briefs, composed, machine, numbered
from .asks import Ask
from .outcomes import Done, Outcome, Reported
from .kinds import Action as Verb
from .writes import Hub, Write, written


def instruct(state: any_state.State, ask: Ask, hub: Hub) -> Outcome:
    """Say what to do by hand, where no REST call does it (enabling auto-merge).

    Args:
        state: the state.
        ask: unused.
        hub: unused.

    Returns:
        The brief.
    """
    return Reported(brief=briefs.brief(state))


def noted(hub: Hub, do: Verb, number: int, text: str) -> Outcome:
    """Comment on an item.

    Args:
        hub: the edge that writes.
        do: the action.
        number: the item.
        text: the comment.

    Returns:
        ``Done``.
    """
    written(hub, Write(do=Verb.NOTE, number=number, text=text))
    return Done(do=do)


def impossible(state: any_state.State, ask: Ask, hub: Hub) -> Outcome:
    """Say that only the owner can act, with the owner's ruling.

    Args:
        state: the state, whose rule is the owner's.
        ask: unused.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    text = composed.impossible_text(briefs.brief(state), machine.ruling_of(state))
    return noted(hub, Verb.IMPOSSIBLE, numbered.number_of(state), text)


def stalled(state: any_state.Overdue, ask: Ask, hub: Hub) -> Outcome:
    """Say that a wait outlived its bound.

    Args:
        state: the item and what it waited on.
        ask: unused.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    text = composed.stalled_text(
        briefs.brief(state.was),
        state.on.name,
        briefs.aged(state.waited),
        briefs.aged(state.until),
    )
    return noted(hub, Verb.STALLED, numbered.number_of(state.was), text)
