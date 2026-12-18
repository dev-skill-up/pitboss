"""Runner pressure in the commands (keyword: runner-pressure)."""

import argparse
import dataclasses
import datetime
from collections.abc import Callable, Sequence

from . import actions, briefs, census, hub, machine, outcomes, runners, seen, unstarted
from . import any_state
from . import pressure_states as ps
from .kinds import Do

Step = Callable[[Do, any_state.State, actions.Ask, actions.Hub], actions.Outcome]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Pressing:
    """The state of the runners, and what it makes of the gates.

    Attributes:
        state: the state of the runners.
        gates: the caller's hold, and whether the state holds the writes.
        never_started: the queued runs GitHub never started, which hold nothing.
    """

    state: ps.Pressure | None
    gates: seen.Gates
    never_started: Sequence[unstarted.NeverStarted] = ()


def read(options: argparse.Namespace, call: hub.Runner, repo: str) -> Pressing:
    """Read the state of the runners of a repository, and the gates it makes.

    ``next`` and ``act`` read their ``--hold`` here, and only here.

    Args:
        options: the command line, whose ``--hold`` the gates take.
        call: runs ``gh``.
        repo: ``owner/name``.

    Returns:
        The state and the gates.
    """
    return of_repo(call, repo, options.now(), options.hold)


def gates_of(options: argparse.Namespace, call: hub.Runner, repo: str) -> seen.Gates:
    """Read the gates of a repository's runners and the caller's hold.

    ``check-ready`` and ``review-form`` read a PR under them, as ``act`` does.

    Args:
        options: the command line, whose ``--hold`` the gates take.
        call: runs ``gh``.
        repo: ``owner/name``.

    Returns:
        The gates.
    """
    return read(options, call, repo).gates


def of_repo(
    call: hub.Runner, repo: str, now: datetime.datetime, hold: bool
) -> Pressing:
    """Read the state of the runners of one repository, and the gates it makes.

    ``next``, ``act`` and ``pressure`` read the runners here, and only here.

    Args:
        call: runs ``gh``.
        repo: ``owner/name``.
        now: the time.
        hold: the caller's hold.

    Returns:
        The state and the gates.
    """
    reading = runners.read(call, repo, now)
    gates = seen.Gates(hold=hold, pressure=machine.presses(reading.pressure), now=now)
    return Pressing(
        state=reading.pressure, gates=gates, never_started=reading.never_started
    )


def pressure_command(
    options: argparse.Namespace, call: hub.Runner, git: hub.Runner
) -> int:
    """Print the state of the runners of each repository named, and nothing else.

    It reads as ``next`` does and writes nothing.

    Args:
        options: the command line.
        call: runs ``gh``.
        git: unused.

    Returns:
        1 when the state of a repository holds a push, else 0.
    """
    found = [(r, of_repo(call, r, options.now(), False)) for r in options.repos]
    for repo, pressed in found:
        print(census.runners_line(repo, pressed.state))
    return int(any(pressed.gates.pressure for _, pressed in found))


def refusing(pressed: ps.Pressure) -> Step:
    """Make the run that holds an action and says why.

    Args:
        pressed: the state of the runners.

    Returns:
        A run that does nothing and gives ``Refused``.
    """

    def held(
        do: Do, state: any_state.State, ask: actions.Ask, edge: actions.Hub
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


def stepping(do: Do, pressed: ps.Pressure | None, otherwise: Step) -> Step:
    """Choose how an action runs: held by the runners, or as the machine says.

    Args:
        do: the action.
        pressed: the state of the runners.
        otherwise: how the action runs when nothing holds it.

    Returns:
        The run.
    """
    if pressed is None:
        return otherwise
    holding = machine.presses(pressed) and do in machine.PRESSURE_HOLDS
    return {True: refusing(pressed), False: otherwise}[holding]
