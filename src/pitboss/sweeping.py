"""The action on a remote branch: delete it or say it is kept (stale-branches)."""

import functools
from collections.abc import Callable, Mapping

from . import branch_states, branches, outcomes, pending, writes
from .kinds import Action as Verb, Do

Act = Callable[[branch_states.Branch, writes.Hub], outcomes.Outcome]


def delete(state: branch_states.Branch, hub: writes.Hub) -> outcomes.Outcome:
    """Delete the branch.

    Args:
        state: the branch.
        hub: the edge that writes.

    Returns:
        ``Done``, or ``Failed``.
    """
    return writes.written(hub, writes.Write(do=Verb.DELETE_BRANCH, branch=state.name))


ACTIONS: Mapping[Verb, Act] = {Verb.DELETE_BRANCH: delete}


def run(do: Do, state: branch_states.Branch, hub: writes.Hub) -> outcomes.Outcome:
    """Run the action the machine named for the branch.

    Args:
        do: the action.
        state: the branch.
        hub: the edge that writes.

    Returns:
        What happened.
    """
    return pending.run(
        do,
        lambda v: outcomes.settled(v, lambda: ACTIONS[v](state, hub)),
        lambda: branches.brief(state),
    )


@functools.singledispatch
def said(outcome: outcomes.Outcome, name: str, past: str) -> str:
    """Say what happened to a branch whose action wrote or was refused.

    Args:
        outcome: what its action gave.
        name: the branch.
        past: ``deleted`` for a run, ``would delete`` for a dry run.

    Returns:
        One line.
    """
    return f"{name}: {past}"


def said_reported(outcome: outcomes.Reported, name: str, past: str) -> str:
    """Say a branch that is kept, or that the caller does by hand.

    Args:
        outcome: the brief.
        name: unused.
        past: unused.

    Returns:
        The brief.
    """
    return outcome.brief


said.register(outcomes.Reported, said_reported)


def said_failed(outcome: outcomes.Failed, name: str, past: str) -> str:
    """Say a branch whose delete failed.

    Args:
        outcome: the failure.
        name: the branch.
        past: unused.

    Returns:
        One line.
    """
    return f"{name}: not deleted: {outcome.message}"


said.register(outcomes.Failed, said_failed)
