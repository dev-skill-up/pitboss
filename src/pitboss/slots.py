"""The idle-slot lines ``next`` prints first, and ``act-slot`` (keyword: idle-slot).

An idle slot of the ledger (``ledger.py``) is said first; its action takes the item
named, and its row says so: the agent, the item, the time and the worktree.
"""

import argparse
import collections.abc
import dataclasses
import datetime
import pathlib

from . import briefs, census, hub, machine, outcomes, pending
from .kinds import Action as Verb, Unparseable
from .ledger import Row, held, idle, made, read_ledger, row_of, rows
from . import slot_states
from .slot_states import SlotIdle
from .worktree_kept import PROC, working_directories


def lines(options: argparse.Namespace, ready: collections.abc.Sequence[str]) -> str:
    """Say each idle slot of ``--slots``, then each row of it that cannot be read.

    Args:
        options: the command line; ``slots`` is the ledger, empty for none.
        ready: the items whose rule is an action, in the order of work
            (``ranking.ready``).

    Returns:
        The lines, each ended; nothing without ``--slots``.
    """
    if not options.slots:
        return ""
    book = read_ledger(options.slots)
    cwds = working_directories(PROC)
    found = idle(book, cwds, options.now(), ready)
    bad = [x for x in book.rows if isinstance(x, Unparseable)]
    said = [census.idle_line(x) for x in found]
    said += [f"{book.path}: {census.reported(x, briefs.unparsed(x))}" for x in bad]
    return "".join(f"{x}\n" for x in said)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Taking:
    """What ``ASSIGN`` writes: the ledger with the slot's row set.

    Attributes:
        write: writes the ledger file.
        text: the ledger as read.
        agent: the agent the slot is given to.
        worktree: its directory, ``-`` for none.
        now: the time the row is set.
    """

    write: collections.abc.Callable[[pathlib.Path, str], None]
    text: str
    agent: str
    worktree: str
    now: datetime.datetime


def names(line: str, slot: str) -> bool:
    """Say whether a line of the ledger is a slot's row.

    Args:
        line: the line.
        slot: the slot.

    Returns:
        Whether it is.
    """
    found = row_of(line)
    return isinstance(found, Row) and found.slot == slot


def taken(taking: Taking, state: SlotIdle) -> str:
    """Make the ledger with the slot's row set to its new agent and the head.

    Args:
        taking: the ledger as read and what the row is set to.
        state: the slot.

    Returns:
        The ledger; every other line as it was.
    """
    since = taking.now.isoformat()
    new = "\t".join((state.slot, taking.agent, state.head, since, taking.worktree))
    lines = taking.text.splitlines()
    return "".join(f"{new if names(x, state.slot) else x}\n" for x in lines)


def assign(taking: Taking, state: SlotIdle) -> outcomes.Outcome:
    """Record that an idle slot took the head.

    Args:
        taking: what is written.
        state: the slot.

    Returns:
        ``Done``; a failed write raises, and ``outcomes.settled`` says it.
    """
    taking.write(pathlib.Path(state.ledger), taken(taking, state))
    return outcomes.Done(do=Verb.ASSIGN)


def write_ledger(path: pathlib.Path, text: str) -> None:
    """Write the ledger, saying a refusal as a failure.

    Args:
        path: the file.
        text: what it holds.
    """
    outcomes.by_system(lambda: path.write_text(text))


# The action of the machine an idle slot runs (the tables of the actions, pitboss#611).
ACTIONS: collections.abc.Mapping[
    Verb, collections.abc.Callable[[Taking, SlotIdle], outcomes.Outcome]
] = {Verb.ASSIGN: assign}


def free_row(text: str, slot: str) -> collections.abc.Sequence[Row]:
    """Find a slot's row when it holds nothing live.

    Args:
        text: the ledger.
        slot: the slot.

    Returns:
        Its row, or none when it is not in the ledger or is held.
    """
    cwds = working_directories(PROC)
    found = [x for x in rows(text) if isinstance(x, Row) and x.slot == slot]
    return [x for x in found if not held(x, cwds)]


def run(options: argparse.Namespace, text: str, row: Row) -> outcomes.Outcome:
    """Run the machine's action on a free slot.

    Args:
        options: the command line.
        text: the ledger as read.
        row: the slot's row.

    Returns:
        What the action gave.
    """
    clock = options.now()
    state = made(options.ledger, row, clock - row.since, options.task)
    taking = Taking(
        write=write_ledger,
        text=text,
        agent=options.agent,
        worktree=options.worktree,
        now=clock,
    )
    return pending.run(
        machine.next_rule(state).do,
        lambda v: outcomes.settled(v, lambda: ACTIONS[v](taking, state)),
        lambda: slot_states.brief(state),
    )


def act_slot_command(
    options: argparse.Namespace, call: hub.Runner, git: hub.Runner
) -> int:
    """Give a free slot the item named, through the machine.

    Args:
        options: the command line: ``ledger``, ``slot``, ``agent``, ``task`` and
            ``worktree``.
        call: runs ``gh``; not used.
        git: runs ``git``; not used.

    Returns:
        1 when the ledger cannot be read, the slot is held or not in it, or the
        write failed, else 0.
    """
    try:
        text = pathlib.Path(options.ledger).read_text()
    except OSError as bad:
        print(f"{options.ledger}: cannot read the slot ledger ({bad.strerror})")
        return 1
    found = free_row(text, options.slot)
    if not found:
        print(f"{options.ledger}: slot {options.slot} is held or not in the ledger")
        return 1
    outcome = run(options, text, found[0])
    print(outcome)
    return int(isinstance(outcome, outcomes.Failed))
