"""Runner pressure on a ticket: it holds the PR, never the worker (pressure)."""

from collections.abc import Mapping
from typing import Callable

from . import any_state, ticket_states

Gate = Callable[[any_state.State], any_state.State]


def pressed(state: any_state.State) -> any_state.State:
    """Hold the PR of a ticket that is ready to start; the worker starts.

    Args:
        state: the state.

    Returns:
        ``TicketPressed`` for ``TicketNeedsPr``, any other state as it is.
    """
    match state:
        case ticket_states.TicketNeedsPr(number=number, form=form):
            return ticket_states.TicketPressed(number=number, form=form)
        case _:
            return state


def unchanged(state: any_state.State) -> any_state.State:
    """Keep the state when the runners are not under pressure.

    Args:
        state: the state.

    Returns:
        The state.
    """
    return state


GATE: Mapping[bool, Gate] = {True: pressed, False: unchanged}
