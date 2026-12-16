"""The lines pitboss prints for a state: its brief, and its action with it."""

from collections.abc import Sequence

from pitboss import (
    any_state,
    branch_states,
    branches,
    briefs,
    census,
    pressure_states,
    unstarted,
)
from pitboss.slot_states import SlotIdle
from pitboss.worktree_states import WorktreeStale, brief as worktree_brief

from .every_state import every


def brief_of(state: object) -> str | None:
    """Say the brief pitboss prints for a state.

    Args:
        state: the state.

    Returns:
        Its brief; none for a recheck or a waiting run, which print none.
    """
    match state:
        case pressure_states.Queue() | pressure_states.Backlog():
            return briefs.brief_pressure(state)
        case branch_states.BranchStale():
            return branches.brief(state)
        case WorktreeStale():
            return worktree_brief(state)
        case SlotIdle():
            return census.idle_line(state)
        case unstarted.NeverStarted():
            return census.brief_never_started(state)
        case _ if isinstance(state, any_state.State):
            return briefs.brief(state)
    return None


def printed() -> Sequence[str]:
    """Say every line pitboss prints for a state: its brief, and with its action.

    Returns:
        The lines.
    """
    said = [(x, brief_of(x)) for _, x in every()]
    return [
        *[b for _, b in said if b is not None],
        *[
            census.reported(x, b)
            for x, b in said
            if b is not None and isinstance(x, any_state.State)
        ],
        census.CLEAR,
    ]
