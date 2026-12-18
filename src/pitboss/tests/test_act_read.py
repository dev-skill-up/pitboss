"""``check-ready`` prints the state ``act``'s own read gives (keyword: one-parse).

pitboss#732: ``act`` reads a PR with ``cli.watched_pull``, which reads a wait past its
bound as ``OVERDUE``; ``check-ready`` read it without that, so an overdue PR was
one more state the two commands named apart. Both run here as the command line
gives them, on one real PR's answers (``readyworld``).
"""

import argparse
import contextlib
import dataclasses
import datetime
import io
import unittest

from hamcrest import assert_that, equal_to

from pitboss import briefs, census, cli, pressing, ready

from . import readyworld as rw

QUIRE, NUMBER = "bats-lang/quire", 1157
# A day after quire#1157 last changed (``2026-12-01T04:28:04Z``).
LATER = datetime.datetime(2026, 12, 2, tzinfo=datetime.timezone.utc)
# Not plan-checked, a draft whose checks run: it waits for them, 3h at most.
RUNNING = rw.Case(pr=rw.QUIRE_PULL, checks=rw.RUNNING_RUNS)
OVERDUE_LINE = (
    "bats-lang/quire#1157: OVERDUE -> STALLED: PR #1157: wait for the checks of "
    "the draft before its plan check check, android / build-android; it waited"
)


def act_line(case: rw.Case) -> str:
    """Read a case with ``act``'s own read, and say its state as ``act`` does.

    ``cli.watched_pull`` is that read (``test_act_reads_so``).

    Args:
        case: the PR and its changes.

    Returns:
        The census line and the brief.
    """
    run = rw.answers(case)
    gates = pressing.of_repo(run, QUIRE, LATER, False).gates
    state = cli.watched_pull(run, QUIRE, NUMBER, gates)
    return f"{census.line(QUIRE, state)}: {briefs.brief(state)}"


def check_ready_line(case: rw.Case) -> str:
    """Run ``check-ready`` as the command line gives it, on a case's answers.

    Args:
        case: the PR and its changes.

    Returns:
        The line it printed.
    """
    run = rw.answers(case)
    options = argparse.Namespace(repo=QUIRE, pr=NUMBER, hold=False, now=lambda: LATER)
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        ready.check_ready_command(
            getattr(cli.COMMANDS["check-ready"], "args")[0], options, run, run
        )
    return out.getvalue().rstrip("\n")


class TestActRead(unittest.TestCase):
    """``check-ready``'s line is the one of the state ``act``'s command reads."""

    def test_an_overdue_pr(self) -> None:
        """A PR whose wait is past its bound is ``OVERDUE`` in both commands."""
        line = act_line(RUNNING)
        assert_that(
            (check_ready_line(RUNNING), line.startswith(OVERDUE_LINE)),
            equal_to((line, True)),
        )

    def test_act_reads_so(self) -> None:
        """``act`` reads a PR with ``cli.watched_pull``."""
        assert_that(cli.READS["act"], equal_to(cli.watched_pull))

    def test_a_pr_that_waits(self) -> None:
        """The same PR, read before its bound, is one state in both commands."""
        early = dataclasses.replace(RUNNING, checks=rw.GREEN_RUNS)
        assert_that(check_ready_line(early), equal_to(act_line(early)))
