"""A red ``check-ready`` left at the head from before the PR was ready (pitboss#599).

The check reads the plan check and the review, so a run before them failed, and
GitHub runs it again only on a push or by hand. quire#1147 (real, ``real.py``) is
plan-checked, reviewed and approved at its head, and its base keeps a merge queue;
each case gives it the check runs of one of the two PRs the ticket names:

* quire#1243 at d025070: every check done, ``check-ready`` red from before the
  review, in the same done workflow run (``ENQUEUE`` was chosen); auto-merge was
  then enabled and the PR still sat.
* quire#1327 at 51f7f34: ``check-ready`` red (job 147676660127) in the workflow
  run of all its CI (suite 130088009290), which ran on until 18:34:45: first a
  job of that run still going, then every job done (``WAIT`` was chosen).

A check still going in another workflow run does not hold the rerun.
"""

import contextlib
import dataclasses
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
from .real import read_answers, unmarked

# quire#1147 as GitHub answered it: plan-checked, reviewed and approved at its head;
# its .md files left out (``unmarked``), since that approval is none (pitboss#635).
REVIEWED = Case(pr=unmarked(read_answers("bats-lang/quire", 1147)))
JOB = 147676660127
# A check run: its name, status, conclusion and its workflow run's check suite.
Row = tuple[str, str, str | None, int]
DONE: Sequence[Row] = (
    ("check-ready", "completed", "failure", 1),
    ("check", "completed", "success", 1),
    ("android / build-android", "completed", "success", 1),
    ("android / smoke-test", "completed", "success", 1),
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
# A run of check-ready again after quire#1147's review (17:34:53Z), failed again.
AGAIN: Sequence[Row] = (*DONE, ("check-ready", "completed", "failure", 1))
# Each run of check-ready in order: its job and when it started.
READY_RUNS = ((JOB, "2026-11-30T17:00:00Z"), (147800000000, "2026-12-08T19:00:00Z"))
LINE = "bats-lang/quire#1147: {} -> {}"
# What GitHub answers in a PR's ``auto_merge`` once it is enabled.
AUTO_MERGE = {"enabled_by": {"login": "moshez"}, "merge_method": "merge"}


def checks(rows: Sequence[Row]) -> str:
    """Check runs in their workflow runs, ``check-ready``'s of the job named.

    Args:
        rows: each run.

    Returns:
        The slurped answer.
    """
    page = json.loads(world.checks(*[given[:3] for given in rows]))[0]
    ready = iter(READY_RUNS)
    for each, given in zip(page["check_runs"], rows, strict=True):
        each["check_suite"] = {"id": given[3]}
        number, started = next(ready) if given[0] == "check-ready" else (0, "")
        each["id"] = number or each["id"]
        each["started_at"] = started or READY_RUNS[0][1]
    return json.dumps([page])


def runner(rows: Sequence[Row], case: Case = REVIEWED) -> Writing:
    """A ``gh`` that answers quire#1147 with these check runs, open alone.

    Args:
        rows: the check runs of its head.
        case: the PR and its changes.

    Returns:
        The runner.
    """
    listed = json.dumps([[{"number": REVIEWED.pr.number}]])
    table = {
        "pulls?state=open": listed,
        **table_of(case),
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


def census_line(
    rows: Sequence[Row], sight: fc.Sight = fc.Sight.WHOLE, case: Case = REVIEWED
) -> str:
    """Read quire#1147 with these check runs, and say it as ``census`` does.

    Args:
        rows: the check runs of its head.
        sight: what of it is looked at.
        case: the PR and its changes.

    Returns:
        Its state and the action the machine takes.
    """
    texts = hub.fetch(runner(rows, case), REVIEWED.pr.repo, REVIEWED.pr.number)
    gates = parse.Gates(sight=sight)
    state = parse.pull(texts, REVIEWED.pr.repo, REVIEWED.pr.number, gates)
    return census.line(REVIEWED.pr.repo, state)


class TestStaleCheckReady(unittest.TestCase):
    """A red check-ready from before the review is rechecked: not queued, not waited."""

    def test_states(self) -> None:
        """quire#1243 and quire#1327 once its run was done are RECHECK_READY.

        Before, a job of check-ready's own workflow run still going (quire#1327
        until 18:34:45): GitHub cannot run it again yet. Read as check-ready reads
        it, the failed run is not read.
        """
        found = (
            census_line(DONE),
            census_line(RUN_GOING),
            census_line(DONE, fc.Sight.WITHOUT_CI),
        )
        expected = (
            LINE.format("RECHECK_READY", "RERUN_JOB"),
            LINE.format("CHECKS_PENDING", "WAIT"),
            LINE.format("QUEUEABLE", "ENQUEUE"),
        )
        assert_that(found, equal_to(expected))

    def test_next_every_check_done(self) -> None:
        """quire#1243: next prints the recheck of the job, not ENQUEUE."""
        out = run(cli.main, "next", "--repo", REVIEWED.pr.repo, call=runner(DONE))[1]
        expected = (
            f"none bats-lang/quire RERUN_JOB: PR #1147: recheck check-ready: run its "
            f"job {JOB} again\n"
        )
        assert_that(out, equal_to(expected))

    def test_failed_again_after_the_review(self) -> None:
        """A check-ready run started after the newest review that failed is red.

        It read the PR as it is, so it is not run again on every sweep.
        """
        found = census_line(AGAIN)
        assert_that(found, equal_to(LINE.format("CHECK_RED", "PUSH")))

    def test_auto_merge_on(self) -> None:
        """quire#1243 after ENQUEUE: auto-merge on, check-ready red: RECHECK_READY."""
        enabled = dataclasses.replace(REVIEWED, pull={"auto_merge": AUTO_MERGE})
        found = census_line(DONE, case=enabled)
        assert_that(found, equal_to(LINE.format("RECHECK_READY", "RERUN_JOB")))

    def test_held(self) -> None:
        """A hold label holds the rerun, with auto-merge off and on.

        With auto-merge on, a rerun that turns check-ready green lets the queue
        merge a PR its owner holds.
        """
        held = {"labels": [{"name": "hold"}]}
        cases = (held, {**held, "auto_merge": AUTO_MERGE})
        found = [
            census_line(DONE, case=dataclasses.replace(REVIEWED, pull=pull))
            for pull in cases
        ]
        assert_that(found, equal_to([LINE.format("HELD", "WAIT")] * 2))

    def test_another_run_going(self) -> None:
        """A check of another workflow run still going does not make it a wait."""
        out = run(cli.main, "next", "--repo", REVIEWED.pr.repo, call=runner(ELSEWHERE))[
            1
        ]
        assert_that(
            out, starts_with("none bats-lang/quire RERUN_JOB: PR #1147: recheck")
        )

    def test_act_runs_the_job_again(self) -> None:
        """act runs the failed job again, and writes nothing else."""
        _, written = command("act", ELSEWHERE)
        path = f"repos/bats-lang/quire/actions/jobs/{JOB}/rerun"
        assert_that(written, equal_to([["api", "-X", "POST", path]]))
