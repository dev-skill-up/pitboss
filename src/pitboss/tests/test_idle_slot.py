"""``next`` says a worker slot that holds nothing live while work is ready (idle-slot).

pitboss#712, a regression of pitboss#450: on 2026-12-13 the one slot sat idle for
2.5 hours with a p0 ready, and no line of ``next`` said so.
"""

import contextlib
import datetime
import io
import json
import pathlib
import subprocess
import sys
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, equal_to, starts_with

from pitboss import ambients, cli, hub

from .cliworld import HIGH_LABEL, NOW, fake, issues
from .worktreeworld import scratch

FIRST = "IDLE SLOT: free for 150 minutes, head is o/r#8"


def ticket(number: int) -> dict[str, object]:
    """Make a ticket of the open issues answer, p1, opened a day before the clock.

    Args:
        number: the ticket.

    Returns:
        Its row.
    """
    opened = (NOW - datetime.timedelta(days=1)).isoformat()
    return {
        "number": number,
        "state": "open",
        "title": "U",
        "labels": HIGH_LABEL,
        "created_at": opened,
    }


def ready(*numbers: int) -> hub.Runner:
    """Make a ``gh`` whose repository has no PR and these tickets, each ready.

    Args:
        *numbers: the tickets.

    Returns:
        The runner.
    """
    return fake(
        runs={
            "pulls?state=open": json.dumps([[]]),
            "issues?state=open": issues(*map(ticket, numbers)),
        }
    )


def row(slot: str, agent: str, task: str, minutes: int, worktree: str) -> str:
    """Make a row of the ledger: slot, agent, task, the time it was set, worktree.

    Args:
        slot: the slot.
        agent: the agent in it, ``-`` when it was handed back.
        task: the item it was given.
        minutes: how long before the clock the row was set.
        worktree: the worker's worktree, ``-`` for none.

    Returns:
        The line.
    """
    since = (NOW - datetime.timedelta(minutes=minutes)).isoformat()
    return "\t".join((slot, agent, task, since, worktree)) + "\n"


def ledger(case: unittest.TestCase, *rows: str) -> pathlib.Path:
    """Write a ledger that goes when the test ends.

    Args:
        case: the test.
        *rows: its lines.

    Returns:
        Its path.
    """
    path = scratch(case) / "slots.tsv"
    path.write_text("".join(rows))
    return path


def following(
    path: pathlib.Path, call: hub.Runner, *more: str
) -> tuple[int, Sequence[str]]:
    """Run ``next`` with the ledger, the clock at ``NOW``.

    Args:
        path: the ledger.
        call: the fake ``gh``.
        *more: more of the command line.

    Returns:
        The status and the lines printed.
    """
    argv = ["next", "--repo", "o/r", "--slots", str(path), *more]
    at = ambients.Ambient(shell=lambda text: "", now=lambda: NOW)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(argv, call, call, at)
    return code, out.getvalue().splitlines()


def poller(case: unittest.TestCase, where: pathlib.Path) -> None:
    """Start a process that runs in a directory until the test ends: a poller.

    Args:
        case: the test.
        where: the directory.
    """
    child = subprocess.Popen(
        [sys.executable, "-c", "input()"], cwd=where, stdin=subprocess.PIPE
    )
    case.addCleanup(child.wait)
    case.addCleanup(child.communicate, b"\n")


class IdleSlot(unittest.TestCase):
    """The case of pitboss#712 and of pitboss#450."""

    def test_a_slot_handed_back_150_minutes_ago_is_the_first_line(self) -> None:
        """One ready ticket, nothing in the worktree: the line, first."""
        tree = scratch(self)
        path = ledger(self, row("opus1", "-", "o/r#5", 150, str(tree)))
        code, lines = following(path, ready(8))
        assert_that(code, equal_to(0))
        assert_that(lines[0], starts_with(FIRST))

    def test_a_live_poller_holds_the_slot(self) -> None:
        """The same ledger, a process in the worktree: no line."""
        tree = scratch(self)
        poller(self, tree)
        path = ledger(self, row("opus1", "-", "o/r#5", 150, str(tree)))
        _, lines = following(path, ready(8))
        assert_that([x for x in lines if x.startswith("IDLE SLOT")], equal_to([]))

    def test_a_slot_with_an_agent_is_held(self) -> None:
        """A row that names an agent: no line."""
        path = ledger(self, row("opus1", "worker-a", "o/r#5", 150, "-"))
        _, lines = following(path, ready(8))
        assert_that([x for x in lines if x.startswith("IDLE SLOT")], equal_to([]))

    def test_free_for_more_than_ten_minutes_is_said(self) -> None:
        """pitboss#450's bound: eleven minutes is said, ten is not."""
        said = [
            following(ledger(self, row("s", "-", "-", m, "-")), ready(8))[1][0]
            for m in (10, 11)
        ]
        assert_that(said[0].startswith("IDLE SLOT"), equal_to(False))
        assert_that(said[1], starts_with("IDLE SLOT: free for 11 minutes, head is"))

    def test_no_ready_work_no_line(self) -> None:
        """No item has an action: the slot is free, and no line says so."""
        path = ledger(self, row("opus1", "-", "-", 150, "-"))
        _, lines = following(path, ready())
        assert_that([x for x in lines if x.startswith("IDLE SLOT")], equal_to([]))

    def test_an_item_a_held_slot_works_is_no_head(self) -> None:
        """The one ready ticket is another slot's task: no line."""
        path = ledger(
            self,
            row("opus1", "worker-a", "o/r#8", 30, "-"),
            row("opus2", "-", "-", 150, "-"),
        )
        _, lines = following(path, ready(8))
        assert_that([x for x in lines if x.startswith("IDLE SLOT")], equal_to([]))

    def test_each_idle_slot_gets_the_next_head(self) -> None:
        """Two idle slots, two ready tickets: a line each, each its own head."""
        path = ledger(
            self, row("opus1", "-", "-", 150, "-"), row("opus2", "-", "-", 20, "-")
        )
        _, lines = following(path, ready(8, 9))
        assert_that(lines[0], starts_with(FIRST))
        assert_that(
            lines[1], starts_with("IDLE SLOT: free for 20 minutes, head is o/r#9")
        )
