"""The state of a worker slot that holds nothing live while work is ready.

(keyword: idle-slot, pitboss#712, the check of pitboss#450 lost in the rewrite) The
ledger of the slots (``next --slots``) says, for each slot, the agent in it (``-``
once it handed back), the item it was given, when the row was set and its worktree.
A slot is held while its row names an agent, or while a process runs in its
worktree (a poller); otherwise it is idle once it has been free for more than
``FREE_MINUTES``, and the action is to give it the head of ``next``.
"""

import dataclasses
import datetime
from typing import ClassVar

from .kinds import Tag

# pitboss#450's bound: a slot free for longer than this with ready work is idle.
FREE_MINUTES = 10


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class SlotIdle:
    """A worker slot free for more than ``FREE_MINUTES`` while work is ready.

    Attributes:
        ledger: the ledger file, as named on the command line.
        slot: the slot's name.
        task: the item the slot was last given, ``-`` for none.
        worktree: the worktree of its last worker, ``-`` for none.
        free: how long since its row was set (the hand-back).
        head: the first ready item no held slot works on, ``owner/name#number``.
        tag: its tag.
    """

    ledger: str
    slot: str
    task: str
    worktree: str
    free: datetime.timedelta
    head: str
    tag: ClassVar[Tag] = Tag.SLOT_IDLE


def minutes(state: SlotIdle) -> int:
    """Say how long a slot has been free.

    Args:
        state: the state.

    Returns:
        The whole minutes.
    """
    return int(state.free.total_seconds() // 60)


def brief(state: SlotIdle) -> str:
    """Say what is done with an idle slot: it takes the head, and the ledger says so.

    Args:
        state: the state.

    Returns:
        One line; the slot's own worker is resumed when the head is its task.
    """
    how = {True: "resume its worker", False: "start a worker"}[state.head == state.task]
    return (
        f"slot {state.slot}, last given {state.task}: {how} on {state.head}, the "
        f"first ready item; pitboss act-slot {state.ledger} {state.slot} AGENT "
        f"{state.head} --worktree DIRECTORY records it"
    )
