"""``check-ready`` reads the clock it is given, not the wall clock (keyword: one-parse).

Its line is ``act``'s, ``OVERDUE`` included, so a test that ran it on the wall
clock held only while the real time was past the fixture's bound.
"""

import contextlib
import dataclasses
import datetime
import io
import unittest
from collections.abc import Mapping

from hamcrest import assert_that, equal_to

from pitboss import cli

from .cliworld import clocked, run
from .readyworld import RUNNING_RUNS, Case, answers
from .real import read_answers, unmarked

# quire#1147, reviewed, last changed 2026-11-30T18:44:33Z; its checks wait 3h.
REVIEWED = Case(pr=unmarked(read_answers("bats-lang/quire", 1147)))
WAITING: Mapping[str, Case] = {
    "running": dataclasses.replace(REVIEWED, checks=RUNNING_RUNS),
    "none run": dataclasses.replace(REVIEWED, checks=()),
}


def states_at(now: datetime.datetime) -> Mapping[str, tuple[int, str]]:
    """Run ``check-ready`` on each waiting case, at a time.

    Args:
        now: the time it is given.

    Returns:
        Its exit status and the state it printed, by case.
    """
    found = {}
    for name, case in WAITING.items():
        argv = ("check-ready", case.pr.repo, str(case.pr.number))
        with contextlib.redirect_stderr(io.StringIO()):
            code, out = run(cli.main, *argv, call=answers(case), ambient=clocked(now))
        found[name] = (code, out.split(": ")[1].split(" ->")[0])
    return found


class TestTheClock(unittest.TestCase):
    """The line follows the clock the command is given."""

    def test_half_an_hour_after_the_pr_changed(self) -> None:
        """Its checks are only pending, at any real time."""
        soon = datetime.datetime(2026, 11, 30, 19, 14, tzinfo=datetime.UTC)
        expected = {
            "running": (0, "CHECKS_PENDING"),
            "none run": (0, "RECHECK_MISSING"),
        }
        assert_that(states_at(soon), equal_to(expected))

    def test_a_day_after_the_pr_changed(self) -> None:
        """Its wait is past its bound, at any real time."""
        later = datetime.datetime(2026, 12, 1, 19, 14, tzinfo=datetime.UTC)
        assert_that(states_at(later), equal_to(dict.fromkeys(WAITING, (0, "OVERDUE"))))
