"""A red ``check-ready`` left at the head from before the PR was ready (pitboss#599).

The check reads the plan check and the review, so a run before them failed, and
GitHub runs it again only on a push or by hand. quire#1147 (real, ``real.py``) is
plan-checked, reviewed and approved at its head, and its base keeps a merge queue;
each case gives it the check runs of one of the two PRs the ticket names:

* quire#1243 at d025070: every check done, ``check-ready`` red from before the
  review, in the same done workflow run (``ENQUEUE`` was chosen).
* quire#1327 at 51f7f34: ``check-ready`` red (job 147676660127) and a check still
  running in another workflow run (``REPORT`` was chosen).
"""

import contextlib
import io
import json
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, equal_to, starts_with

from pitboss import census, cli, hub, parse
from pitboss import facet_types as fc

from . import world
from .cliworld import run
from .doubles import Answering, Table, Writing
from .readyworld import Case, table_of
from .real import read_answers

# quire#1147 as GitHub answered it: plan-checked, reviewed and approved at its head.
REVIEWED = Case(pr=read_answers("bats-lang/quire", 1147))
JOB = 147676660127
# A check run: its name, status, conclusion and its workflow run's check suite.
Row = tuple[str, str, str | None, int]
DONE: Sequence[Row] = (
    ("check-ready", "completed", "failure", 1),
    ("check", "completed", "success", 1),
    ("android / build-android", "completed", "success", 1),
    ("plan", "completed", "success", 1),
)
ELSEWHERE: Sequence[Row] = (
    ("check-ready", "completed", "failure", 1),
    ("plan", "completed", "success", 1),
    ("canonical-files / canonical-files", "in_progress", None, 2),
)
RUN_GOING: Sequence[Row] = (
    ("check-ready", "completed", "failure", 1),
    ("plan", "completed", "success", 1),
    ("e2e (reader)", "in_progress", None, 1),
)
LINE = "bats-lang/quire#1147: {} -> {}"


def checks(rows: Sequence[Row]) -> str:
    """Check runs in their workflow runs, ``check-ready``'s of the job named.

    Args:
        rows: each run.

    Returns:
        The slurped answer.
    """
    page = json.loads(world.checks(*[given[:3] for given in rows]))[0]
    for each, given in zip(page["check_runs"], rows, strict=True):
        each["check_suite"] = {"id": given[3]}
        each["id"] = JOB if given[0] == "check-ready" else each["id"]
    return json.dumps([page])


def runner(rows: Sequence[Row]) -> Writing:
    """A ``gh`` that answers quire#1147 with these check runs, open alone.

    Args:
        rows: the check runs of its head.

    Returns:
        The runner.
    """
    listed = json.dumps([[{"number": REVIEWED.pr.number}]])
    table = {
        "pulls?state=open": listed,
        **table_of(REVIEWED),
        "check-runs": checks(rows),
    }
    return Answering(inner=Table(answers=table))


def command(verb: str, rows: Sequence[Row]) -> tuple[str, Sequence[Sequence[str]]]:
    """Run ``next`` or ``act`` on quire#1147 with these check runs.

    Args:
        verb: the command.
        rows: the check runs of its head.

    Returns:
        What it printed, and what it wrote.
    """
    call = runner(rows)
    argv = (verb, REVIEWED.pr.repo, str(REVIEWED.pr.number))
    with contextlib.redirect_stderr(io.StringIO()):
        out = run(cli.main, *argv, call=call)[1]
    return out, call.written


def census_line(rows: Sequence[Row], sight: fc.Sight = fc.Sight.WHOLE) -> str:
    """Read quire#1147 with these check runs, and say it as ``census`` does.

    Args:
        rows: the check runs of its head.
        sight: what of it is looked at.

    Returns:
        Its state and the action the machine takes.
    """
    texts = hub.fetch(runner(rows), REVIEWED.pr.repo, REVIEWED.pr.number)
    gates = parse.Gates(sight=sight)
    state = parse.pull(texts, REVIEWED.pr.repo, REVIEWED.pr.number, gates)
    return census.line(REVIEWED.pr.repo, state)


class TestStaleCheckReady(unittest.TestCase):
    """A red check-ready from before the review is rechecked: not queued, not waited."""

    def test_states(self) -> None:
        """quire#1243 is RECHECK_READY, not QUEUEABLE; a run still going waits.

        A job of check-ready's own workflow run still going: GitHub cannot run it
        again yet. Read as check-ready reads it, the failed run is not read.
        """
        found = (
            census_line(DONE),
            census_line(RUN_GOING),
            census_line(DONE, fc.Sight.WITHOUT_CI),
        )
        expected = (
            LINE.format("RECHECK_READY", "RERUN_JOB"),
            LINE.format("CHECKS_PENDING", "REPORT"),
            LINE.format("CHECKS_PENDING", "REPORT"),
        )
        assert_that(found, equal_to(expected))

    def test_next_every_check_done(self) -> None:
        """quire#1243: next prints the recheck of the job, not ENQUEUE."""
        out, _ = command("next", DONE)
        expected = (
            f"RERUN_JOB: PR #1147: recheck check-ready: run its job {JOB} again\n"
        )
        assert_that(out, equal_to(expected))

    def test_another_run_going(self) -> None:
        """quire#1327: a check of another workflow run still going is not REPORT."""
        out, _ = command("next", ELSEWHERE)
        assert_that(out, starts_with("RERUN_JOB: PR #1147: recheck check-ready"))

    def test_act_runs_the_job_again(self) -> None:
        """act runs the failed job again, and writes nothing else."""
        _, written = command("act", ELSEWHERE)
        path = f"repos/bats-lang/quire/actions/jobs/{JOB}/rerun"
        assert_that(written, equal_to([["api", "-X", "POST", path]]))
