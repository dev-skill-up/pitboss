"""An idle slot's head is an item a worker acts on, never a note (pitboss#727).

On 2026-12-18 ``next`` gave the idle slot opus1 bats-lang/quire#598, a p2 ticket
blocked on three open items for longer than its bound, and the same run printed the
ticket as STALLED: a note on a wait, which no worker can move.
"""

import dataclasses
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, equal_to, starts_with

from pitboss import cli, ranking
from pitboss.kinds import Tag

from .cliworld import ago, fake, issues, pull_row
from .slotworld import idle_lines, ledger, ran, row

IDLE = "IDLE SLOT: free for 150 minutes, head is"
STALLED = (
    "p0 o/r STALLED: ticket #8: cannot be worked on until o/r#10; it waited on "
    "ITEMS for 400h00m, more than the 336h00m it may"
)
# What GitHub answers for #10, open.
OPEN_TEN = '[{"number": 10, "state": "open"}]'
# Ticket 8, p0, waits on the open #10 for 400 hours, past its bound of 336.
TICKET = {
    "number": 8,
    "state": "open",
    "title": "S",
    "body": "Depends on #10.",
    "labels": [{"name": "p0"}],
    "created_at": ago(400),
    "updated_at": ago(400),
}


def following(case: unittest.TestCase) -> Sequence[str]:
    """Run ``next`` over ``o/r``, ticket 8 and PR 3, with one slot free 150 minutes.

    PR 3 is plan-checked, reviewed and green, so it merges.

    Args:
        case: the test.

    Returns:
        The lines it printed.
    """
    path = ledger(case, row("opus1 - -", 150))
    listed = issues(TICKET, pull_row(ago(1)))
    call = fake(runs={"issues?state=open": listed, "issues/10": OPEN_TEN})
    argv = ["next", "--repo", "o/r", "--slots", str(path)]
    code, out = ran(cli.main, argv, call)
    assert_that(code, equal_to(0))
    return out.splitlines()


class IdleStalled(unittest.TestCase):
    """The case of quire#598: a stalled ticket beside a ready PR."""

    def test_the_ticket_is_stalled_and_the_pull_ready(self) -> None:
        """The run prints the ticket as STALLED and PR 3 as MERGE."""
        lines = following(self)
        assert_that(lines[1:], equal_to([STALLED, "none o/r MERGE: PR #3: merge it"]))

    def test_the_head_is_the_ready_pull(self) -> None:
        """The idle slot's head is PR 3, the first item a worker acts on."""
        said = idle_lines(following(self))
        assert_that(said[0], starts_with(f"{IDLE} o/r#3 -> ASSIGN"))


class Worked(unittest.TestCase):
    """Which states a worker acts on (keyword: idle-slot)."""

    def test_a_note_a_wait_and_the_owner_are_not_worked(self) -> None:
        """STALLED, READ_REFUSED, a wait and the owner's are not; MERGE is."""
        tags = (Tag.OVERDUE, Tag.UNREAD, Tag.TICKET_BLOCKED, Tag.UNPRIORITIZED)
        found = [ranking.worked(Tagged(tag=x)) for x in (*tags, Tag.MERGEABLE)]
        assert_that(found, equal_to([False, False, False, False, True]))


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Tagged:
    """A state as the machine reads it: its tag alone.

    Attributes:
        tag: the tag.
    """

    tag: Tag
