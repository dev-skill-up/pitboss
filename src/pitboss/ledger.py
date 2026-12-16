"""The ledger of the worker slots, and which of them are idle.

(keyword: idle-slot, pitboss#712) The ledger is a file of tab-separated rows, one for
each slot: ``SLOT AGENT TASK SINCE WORKTREE``. AGENT is ``-`` once the slot's worker
handed back; TASK is the item it was given (``owner/name#number``) or ``-``; SINCE
is when the row was set, ISO 8601 with a zone; WORKTREE is the worker's directory or
``-``. Whoever starts or hands back a worker writes the row (``act-slot`` writes the
start). A row that cannot be read is ``Unparseable``, said like any other.
"""

import collections.abc
import dataclasses
import datetime
import os
import pathlib

from .bad import Bad
from .fields import moment
from .kinds import Source, Unparseable
from .slot_states import FREE_MINUTES, SlotIdle
from .worktree_kept import holds

FREE = "-"
Cwds = collections.abc.Sequence[str]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Row:
    """One slot of the ledger.

    Attributes:
        slot: its name.
        agent: the agent in it, ``FREE`` once it handed back.
        task: the item it was given, ``FREE`` for none.
        since: when the row was set.
        worktree: its worker's directory, ``FREE`` for none.
    """

    slot: str
    agent: str
    task: str
    since: datetime.datetime
    worktree: str


Read = Row | Unparseable


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Ledger:
    """A ledger as read.

    Attributes:
        path: its file, as named on the command line.
        rows: its rows, in order.
    """

    path: str
    rows: collections.abc.Sequence[Read]


def bad_row(field: str, value: str) -> Unparseable:
    """Say a ledger, or a row of it, that cannot be read.

    Args:
        field: ``row``, or ``file`` for a file that cannot be read.
        value: the row, or the file and why.

    Returns:
        The state.
    """
    return Unparseable(number=0, source=Source.SLOTS, field=field, value=repr(value))


def row_of(line: str) -> Read:
    """Read one row of the ledger.

    Args:
        line: the row.

    Returns:
        The slot, or ``Unparseable`` for a row of other than five fields, an empty
        slot name or a time with no zone.
    """
    try:
        slot, agent, task, since, worktree = line.split("\t")
        when = moment(Source.SLOTS, {"since": since}, "since")
    except (ValueError, Bad):
        return bad_row("row", line)
    if not slot:
        return bad_row("row", line)
    return Row(slot=slot, agent=agent, task=task, since=when, worktree=worktree)


def rows(text: str) -> collections.abc.Sequence[Read]:
    """Read every row of the ledger; a blank line is none.

    Args:
        text: the ledger.

    Returns:
        Each row, in order.
    """
    return [row_of(line) for line in text.splitlines() if line.strip()]


def read_ledger(path: str) -> Ledger:
    """Read the ledger file.

    Args:
        path: the file.

    Returns:
        Its rows; one ``Unparseable`` when the file cannot be read.
    """
    try:
        return Ledger(path=path, rows=rows(pathlib.Path(path).read_text()))
    except OSError as bad:
        return Ledger(path=path, rows=[bad_row("file", f"{path}: {bad.strerror}")])


def held(row: Row, cwds: Cwds) -> bool:
    """Say whether a slot holds something live.

    Args:
        row: the slot.
        cwds: the working directory of each process.

    Returns:
        Whether an agent is in it or a process (a poller) runs in its worktree.
    """
    tree = os.path.realpath(row.worktree)
    polled = row.worktree != FREE and any(holds(tree, cwd) for cwd in cwds)
    return row.agent != FREE or polled


def slots_of(book: Ledger) -> collections.abc.Sequence[Row]:
    """Say the rows of a ledger that could be read.

    Args:
        book: the ledger.

    Returns:
        Its slots.
    """
    return [x for x in book.rows if isinstance(x, Row)]


def heads(book: Ledger, cwds: Cwds, ready: Cwds) -> collections.abc.Sequence[str]:
    """Say the items an idle slot may take: the ready ones no held slot works on.

    Args:
        book: the ledger.
        cwds: the working directory of each process.
        ready: the items whose rule is an action, in the order of work.

    Returns:
        Them, in the same order.
    """
    busy = {x.task for x in slots_of(book) if held(x, cwds)}
    return [x for x in ready if x not in busy]


def idle(
    book: Ledger, cwds: Cwds, now: datetime.datetime, ready: Cwds
) -> collections.abc.Sequence[SlotIdle]:
    """Find the idle slots and give each the next head, in the order of the ledger.

    Args:
        book: the ledger.
        cwds: the working directory of each process.
        now: the time.
        ready: the items whose rule is an action, in the order of work.

    Returns:
        A state for each slot free for over ``FREE_MINUTES`` while a head is left.
    """
    limit = datetime.timedelta(minutes=FREE_MINUTES)
    free = [x for x in slots_of(book) if not held(x, cwds) and now - x.since > limit]
    pairs = zip(free, heads(book, cwds, ready))
    return [made(book.path, x, now - x.since, head) for x, head in pairs]


def made(path: str, row: Row, free: datetime.timedelta, head: str) -> SlotIdle:
    """Make the state of a slot that takes an item.

    Args:
        path: the ledger file.
        row: the slot.
        free: how long it has been free.
        head: the item.

    Returns:
        The state.
    """
    return SlotIdle(
        ledger=path,
        slot=row.slot,
        task=row.task,
        worktree=row.worktree,
        free=free,
        head=head,
    )
