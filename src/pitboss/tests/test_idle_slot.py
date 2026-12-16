"""``next`` says a worker slot that holds nothing live while work is ready (idle-slot).

pitboss#712, a regression of pitboss#450: on 2026-12-13 the one slot sat idle for
2.5 hours with a p0 ready, and no line of ``next`` said so.
"""

import unittest
from collections.abc import Sequence

from hamcrest import assert_that, equal_to, starts_with

from pitboss import cli

from .slotworld import following, idle_lines, ledger, poller, row
from .worktreeworld import scratch

FIRST = "IDLE SLOT: free for 150 minutes, head is o/r#8"


def handed_back(case: unittest.TestCase, polled: bool) -> tuple[int, Sequence[str]]:
    """Run ``next`` on a slot handed back 150 minutes ago, with one ready ticket.

    Args:
        case: the test.
        polled: whether a process runs in the slot's worktree.

    Returns:
        The status and the lines printed.
    """
    tree = scratch(case)
    for _ in range(int(polled)):
        poller(case, tree)
    path = ledger(case, row("opus1 - o/r#5", 150, str(tree)))
    return following(cli.main, path, 8)


class IdleSlot(unittest.TestCase):
    """The case of pitboss#712 and of pitboss#450."""

    def test_a_slot_handed_back_150_minutes_ago_is_the_first_line(self) -> None:
        """One ready ticket, nothing in the worktree: the line, first."""
        code, lines = handed_back(self, polled=False)
        assert_that(code, equal_to(0))
        assert_that(lines[0], starts_with(FIRST))

    def test_a_live_poller_holds_the_slot(self) -> None:
        """The same ledger, a process in the worktree: no line."""
        assert_that(idle_lines(handed_back(self, polled=True)[1]), equal_to([]))

    def test_a_slot_with_an_agent_is_held(self) -> None:
        """A row that names an agent: no line."""
        path = ledger(self, row("opus1 worker-a o/r#5", 150))
        lines = following(cli.main, path, 8)[1]
        assert_that(idle_lines(lines), equal_to([]))

    def test_free_for_more_than_ten_minutes_is_said(self) -> None:
        """pitboss#450's bound: eleven minutes is said, ten is not."""
        said = [
            idle_lines(following(cli.main, ledger(self, row("s - -", m)), 8)[1])
            for m in (10, 11)
        ]
        assert_that(said[0], equal_to([]))
        assert_that(said[1][0], starts_with("IDLE SLOT: free for 11 minutes, head is"))

    def test_no_ready_work_no_line(self) -> None:
        """No item has an action: the slot is free, and no line says so."""
        path = ledger(self, row("opus1 - -", 150))
        lines = following(cli.main, path)[1]
        assert_that(idle_lines(lines), equal_to([]))

    def test_an_item_a_held_slot_works_is_no_head(self) -> None:
        """The one ready ticket is another slot's task: no line."""
        rows = (row("opus1 worker-a o/r#8", 30), row("opus2 - -", 150))
        lines = following(cli.main, ledger(self, *rows), 8)[1]
        assert_that(idle_lines(lines), equal_to([]))

    def test_each_idle_slot_gets_the_next_head(self) -> None:
        """Two idle slots, two ready tickets: a line each, each its own head."""
        rows = (row("opus1 - -", 150), row("opus2 - -", 20))
        lines = following(cli.main, ledger(self, *rows), 8, 9)[1]
        assert_that(lines[0], starts_with(FIRST))
        assert_that(
            lines[1], starts_with("IDLE SLOT: free for 20 minutes, head is o/r#9")
        )
