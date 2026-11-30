"""The action on a remote branch: delete it or say it is kept (stale-branches)."""

import functools
from collections.abc import Callable, Mapping

from . import branch_states, branches, outcomes, writes
from .kinds import Action as Verb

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


def report(state: branch_states.Branch, hub: writes.Hub) -> outcomes.Outcome:
    """Say why the branch is kept.

    Args:
        state: the branch.
        hub: unused.

    Returns:
        The brief.
    """
    return outcomes.Reported(brief=branches.brief(state))


DO: Mapping[Verb, Act] = {Verb.DELETE_BRANCH: delete, Verb.REPORT: report}


def run(do: Verb, state: branch_states.Branch, hub: writes.Hub) -> outcomes.Outcome:
    """Run the action the machine named for the branch.

    Args:
        do: the action.
        state: the branch.
        hub: the edge that writes.

    Returns:
        What happened.
    """
    return DO[do](state, hub)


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
    """Say a branch that was only reported.

    Args:
        outcome: the report.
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


def said_not_landed(outcome: outcomes.NotLanded, name: str, past: str) -> str:
    """Say a branch whose delete GitHub does not show.

    Args:
        outcome: what was read back.
        name: the branch.
        past: unused.

    Returns:
        One line.
    """
    return f"{name}: NOT LANDED: {outcome.why}"


said.register(outcomes.NotLanded, said_not_landed)
