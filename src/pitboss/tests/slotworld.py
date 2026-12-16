"""A ledger of worker slots, a repository of ready tickets and a poller (idle-slot)."""

import contextlib
import datetime
import io
import json
import pathlib
import subprocess
import sys
import unittest
from collections.abc import Callable, Mapping, Sequence

from pitboss import ambients, hub

from .doubles import Table
from .worktreeworld import scratch

# The clock the commands read; the cliworld tests read the same instant.
NOW = datetime.datetime.fromisoformat("2026-12-09T12:00:00+00:00")

Main = Callable[[list[str], hub.Runner, hub.Runner, ambients.Ambient], int]


def ticket(number: int) -> Mapping[str, object]:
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
        "labels": [{"name": "p1"}],
        "created_at": opened,
    }


def ready(*numbers: int) -> hub.Runner:
    """Make a ``gh`` whose repository has no PR and these tickets, each ready.

    Args:
        *numbers: the tickets.

    Returns:
        The runner.
    """
    rows = json.dumps([[ticket(x) for x in numbers]])
    return Table(answers={"pulls?state=open": "[[]]", "issues?state=open": rows})


def row(fields: str, minutes: int, worktree: str = "-") -> str:
    """Make a row of the ledger: slot, agent, task, the time it was set, worktree.

    Args:
        fields: the slot, the agent (``-`` once handed back) and the task, by spaces.
        minutes: how long before the clock the row was set.
        worktree: the worker's worktree, ``-`` for none.

    Returns:
        The line.
    """
    since = (NOW - datetime.timedelta(minutes=minutes)).isoformat()
    return "\t".join((*fields.split(), since, worktree)) + "\n"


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


def ran(main: Main, argv: Sequence[str], call: hub.Runner) -> tuple[int, str]:
    """Run a command with the clock at ``NOW``.

    Args:
        main: the entry point of the command line.
        argv: the command line.
        call: the fake ``gh``.

    Returns:
        The status and what it printed.
    """
    at = ambients.Ambient(shell=lambda text: "", now=lambda: NOW)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(list(argv), call, call, at)
    return code, out.getvalue()


def following(
    main: Main, path: pathlib.Path, *numbers: int
) -> tuple[int, Sequence[str]]:
    """Run ``next`` over ``o/r`` with the ledger, the tickets named each ready.

    Args:
        main: the entry point of the command line.
        path: the ledger.
        *numbers: the tickets.

    Returns:
        The status and the lines printed.
    """
    argv = ["next", "--repo", "o/r", "--slots", str(path)]
    code, out = ran(main, argv, ready(*numbers))
    return code, out.splitlines()


def idle_lines(lines: Sequence[str]) -> Sequence[str]:
    """Pick the idle-slot lines.

    Args:
        lines: what ``next`` printed.

    Returns:
        Those that say an idle slot.
    """
    return [x for x in lines if x.startswith("IDLE SLOT")]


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
