"""The census: the state every open PR and ticket of every live repository lands in."""

import dataclasses
from collections.abc import Callable, Sequence

from . import briefs
from . import pressure_states
from . import machine
from . import slot_states
from . import any_state
from . import unstarted
from . import worktree_states
from . import kinds, refusal
from .numbered import number_of

BLOCKED = (kinds.Tag.BLOCKED, kinds.Tag.TICKET_BLOCKED)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Counted:
    """What the census found.

    Attributes:
        lines: one line for each item, in the order read.
        unparseable: how many items are ``Unparseable``.
        blocked: how many items are blocked on open items, PRs and tickets.
        conditional: how many tickets state a dependency that names no item.
        owner: how many items are paused for the owner.
    """

    lines: Sequence[str]
    unparseable: int
    blocked: int
    conditional: int
    owner: int


def line(repo: str, state: any_state.State) -> str:
    """Say one item: where it is, its state and the action the machine takes.

    Args:
        repo: ``owner/name``.
        state: the state.

    Returns:
        The line; an ``Unparseable`` shows its source, field and value.
    """
    what = (
        refusal.described(state)
        if isinstance(state, kinds.Unparseable)
        else state.tag.name
    )
    return f"{repo}#{number_of(state)}: {what} -> {machine.next_rule(state).do.name}"


def paused(do: kinds.Do) -> bool:
    """Say whether a rule waits on the owner (pitboss#616).

    Args:
        do: the rule.

    Returns:
        Whether it is the owner's and he has not ruled yet.
    """
    return isinstance(do, kinds.Owner) and do.paused


def of_repos(
    names: Sequence[str], listing: Callable[[str], Sequence[any_state.State]]
) -> Counted:
    """Read every open PR and ticket of some repositories.

    Args:
        names: the repositories.
        listing: reads one repository.

    Returns:
        A line for each item and the count of the unparseable ones.
    """
    found = [(n, x) for n in names for x in listing(n)]
    return Counted(
        lines=[line(n, x) for n, x in found],
        unparseable=sum(isinstance(x, kinds.Unparseable) for _, x in found),
        blocked=sum(x.tag in BLOCKED for _, x in found),
        conditional=sum(x.tag is kinds.Tag.TICKET_CONDITIONAL for _, x in found),
        owner=sum(paused(machine.next_rule(x).do) for _, x in found),
    )


def paused_line(found: Counted | kinds.Unparseable) -> str:
    """Say how many items are paused for the owner, the one thing reported to them.

    Args:
        found: what the census found, or the list of repositories that could not
            be read.

    Returns:
        One line; the count is 0 when nothing could be read.
    """
    count = 0 if isinstance(found, kinds.Unparseable) else found.owner
    return f"Paused for owner: {count}"


def totals(found: Counted) -> Sequence[str]:
    """Say how many items are blocked, conditional, and could not be read.

    Args:
        found: what the census found.

    Returns:
        The lines that end the census.
    """
    return [
        f"Conditional: {found.conditional}",
        f"Blocked: {found.blocked}",
        f"Unparseable: {found.unparseable}",
    ]


def reported(
    state: (
        any_state.State
        | pressure_states.Pressure
        | unstarted.Run
        | worktree_states.WorktreeStale
        | slot_states.SlotIdle
    ),
    brief: str,
) -> str:
    """Say a state's next action and its brief on one line.

    Args:
        state: the state.
        brief: what it says.

    Returns:
        The line.
    """
    return f"{machine.next_rule(state).do.name}: {brief}"


def pressure_line(state: pressure_states.Pressure) -> str:
    """Say the state of the runners as the line that reports it.

    Args:
        state: the state.

    Returns:
        The action the machine takes and the brief, on one line.
    """
    return reported(state, briefs.brief_pressure(state))


CLEAR = "runner pressure: Clear: nothing waits for a runner"


def runners_line(repo: str, state: pressure_states.Pressure | None) -> str:
    """Say the state of the runners of one repository, as ``pressure`` prints it.

    Args:
        repo: ``owner/name``.
        state: the state, none when nothing waits.

    Returns:
        The repository and the line ``next`` prints for the state; ``next`` prints
        none for ``Clear``, so it is said here.
    """
    said = CLEAR if state is None else pressure_line(state)
    return f"{repo}: {said}"


def never_started_lines(found: Sequence[unstarted.NeverStarted]) -> str:
    """Say each queued run GitHub never started as the line that reports it.

    Args:
        found: the runs.

    Returns:
        One line for each, each ended, nothing when there is none.
    """
    return "".join(f"{reported(x, brief_never_started(x))}\n" for x in found)


def worktree_lines(found: Sequence[worktree_states.WorktreeStale]) -> str:
    """Say each worktree that holds nothing as the line that reports it.

    Args:
        found: the worktrees.

    Returns:
        One line for each, each ended, nothing when there is none.
    """
    return "".join(f"{reported(x, worktree_states.brief(x))}\n" for x in found)


def idle_line(state: slot_states.SlotIdle) -> str:
    """Say a worker slot that holds nothing live while work is ready (idle-slot).

    Args:
        state: the slot.

    Returns:
        ``IDLE SLOT: free for N minutes, head is <item>``, then its action.
    """
    return (
        f"IDLE SLOT: free for {slot_states.minutes(state)} minutes, head is "
        f"{state.head} -> {reported(state, slot_states.brief(state))}"
    )


def brief_never_started(state: unstarted.NeverStarted) -> str:
    """Say what to do about a queued run GitHub never started.

    Args:
        state: the run.

    Returns:
        The run, its head and how to end it; runner pressure holds neither way.
    """
    return (
        f"run {state.run} ({state.name}) of {state.head[:7]} never started: no job "
        f"{briefs.aged(state.age)} after its attempt began and a run of its head "
        "finished; "
        "push a new head or cancel it; runner pressure holds neither"
    )
