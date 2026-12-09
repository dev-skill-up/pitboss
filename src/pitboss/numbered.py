"""Which PR or ticket a state is of."""

from . import any_state
from .kinds import Unparseable
from .any_state import Overdue
from .ticket_states import NUMBERED as TICKETS

NUMBERED = (*TICKETS, Unparseable)


def number_of(state: any_state.State) -> int:
    """Say which PR or ticket a state is of.

    Args:
        state: the state.

    Returns:
        Its number, 0 for an input that named none.
    """
    if isinstance(state, Overdue):
        return number_of(state.was)
    if isinstance(state, NUMBERED):
        return state.number
    return state.pr.number
