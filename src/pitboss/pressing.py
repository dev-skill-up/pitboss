"""Runner pressure in the commands (keyword: runner-pressure)."""

import argparse
import dataclasses
from collections.abc import Callable

from . import actions, briefs, hub, machine, outcomes, runners, seen
from . import any_state
from . import pressure_states as ps
from .kinds import Action as Verb

Step = Callable[[Verb, any_state.State, actions.Ask, actions.Hub], actions.Outcome]
READ = {True: runners.told, False: runners.read}


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Pressing:
    """The state of the runners, and what it makes of the gates.

    Attributes:
        state: the state of the runners.
        gates: the caller's hold, and whether the state holds the writes.
    """

    state: ps.Pressure
    gates: seen.Gates


def read(options: argparse.Namespace, call: hub.Runner) -> Pressing:
    """Read the state of the runners of the repository, and the gates it makes.

    ``--pressure`` (deprecated, removal: #577) says it with no read.

    Args:
        options: the command line.
        call: runs ``gh``.

    Returns:
        The state and the gates.
    """
    state = READ[options.pressure](call, options.repo, options.now())
    gates = seen.Gates(hold=options.hold, pressure=machine.presses(state))
    return Pressing(state=state, gates=gates)


def refusing(pressed: ps.Pressure) -> Step:
    """Make the run that holds an action and says why.

    Args:
        pressed: the state of the runners.

    Returns:
        A run that does nothing and gives ``Refused``.
    """

    def held(
        do: Verb, state: any_state.State, ask: actions.Ask, edge: actions.Hub
    ) -> actions.Outcome:
        """Hold the action.

        Args:
            do: the action.
            state: unused.
            ask: unused.
            edge: unused.

        Returns:
            ``Refused``, whose words are the brief of the state of the runners.
        """
        return outcomes.Refused(do=do, why=briefs.brief_pressure(pressed))

    return held


def stepping(do: Verb, pressed: ps.Pressure, otherwise: Step) -> Step:
    """Choose how an action runs: held by the runners, or as the machine says.

    Args:
        do: the action.
        pressed: the state of the runners.
        otherwise: how the action runs when nothing holds it.

    Returns:
        The run.
    """
    holding = machine.presses(pressed) and do in machine.PRESSURE_HOLDS
    return {True: refusing(pressed), False: otherwise}[holding]
