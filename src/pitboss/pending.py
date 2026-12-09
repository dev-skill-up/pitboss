"""Running a rule: an action, or what a state that does not act says (pitboss#611)."""

from collections.abc import Callable

from . import outcomes
from .kinds import Action as Verb, Do, Owner, Wait

Act = Callable[[Verb], outcomes.Outcome]


def run(do: Do, act: Act, brief: Callable[[], str]) -> outcomes.Outcome:
    """Run what the machine named for a state.

    Args:
        do: an action, a wait, the owner's or nothing pending.
        act: runs an action.
        brief: says the state, for a state that does not act.

    Returns:
        What the action gave; for a wait, ``Waiting``; for nothing pending,
        ``Reported``; for the owner's, what the action that says so gave.
    """
    match do:
        case Verb():
            return act(do)
        case Owner():
            return act(Verb.IMPOSSIBLE)
        case Wait(on=on, until=until):
            return outcomes.Waiting(on=on, until=until, brief=brief())
        case _:
            return outcomes.Reported(brief=brief())
