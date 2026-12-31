"""Running a rule: an action, or what a state that does not act says (pitboss#611)."""

from collections.abc import Callable

from . import outcomes
from .kinds import Action as Verb, Do, Ended, Owner

Act = Callable[[Verb], outcomes.Outcome]


def run(do: Do, act: Act, brief: Callable[[], str]) -> outcomes.Outcome:
    """Run what the machine named for a state.

    Args:
        do: an action, a wait, the owner's or the end.
        act: runs an action.
        brief: says the state, for a state that does not act.

    Returns:
        What the action gave; for a wait, ``Waiting``; for a
        terminal state, ``Nothing``; for the owner's, what the
        action that says so gave, or ``Refused`` for a ruling that waits on no one.
    """
    match do:
        case Verb():
            return act(do)
        case Owner(paused=False):
            return outcomes.Refused(do=do, why=brief())
        case Owner():
            return act(Verb.IMPOSSIBLE)
        case Ended():
            return outcomes.Nothing(brief=brief())
        case _:
            return outcomes.Waiting(on=do.on, until=do.until, brief=brief())
