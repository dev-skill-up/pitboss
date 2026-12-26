"""A red ``check-ready`` from before a check it reads turned green (pitboss#742).

quire#1447 (real, ``data/``), the daily relock's PR, at its head 51c175d as GitHub
answered it on 2026-12-26 after 14:12Z: ``check-ready`` (job 160620814369, started
12:52:32Z) failed reading the PR while ``canonical-files`` was red; ``act`` ran
``canonical-files`` again, green at 14:01:56Z. Every other check was green, no
comment was written, and the one red run was read as a failure to push a fix for.

The PR's answer was read once its head had moved, so its head is put back. The
same check runs are read of quire#1147 too, an approved PR that is no relock.
"""

import json
import unittest
from collections.abc import Mapping, Sequence

from hamcrest import assert_that, equal_to

from pitboss import census, cli, hub

from .cliworld import run
from .doubles import Answering, Table, Writing
from .readyworld import Case, table_of, viewed
from .real import PullAnswers, Row, first_row, pull_field, read_answers, unmarked
from .views import View

REPO = "bats-lang/quire"
HEAD = "51c175dba47a1f7091de773e907f4695b7450996"
ANSWERS = read_answers(REPO, 1447)


def at_head(pr: PullAnswers, sha: str) -> Case:
    """A real PR with another head commit.

    Args:
        pr: the PR.
        sha: the commit.

    Returns:
        The PR, its branch as it is.
    """
    head = pull_field(pr, "head")
    assert isinstance(head, dict)
    return Case(pr=pr, pull={"head": {**head, "sha": sha}})


RELOCK = at_head(ANSWERS, HEAD)
# Plan-checked, reviewed and approved at its head on 2026-12-08, before those runs.
REVIEWED = Case(pr=unmarked(read_answers(REPO, 1147)))
OWN = "check-ready"
CANONICAL = "canonical-files / canonical-files"
JOB = 160620814369
CANONICAL_JOB = 160644595918
Changes = Mapping[str, Mapping[str, object]]
AS_IT_WAS: Changes = {}
FAILED = {"conclusion": "failure"}
CANCELLED = {"conclusion": "cancelled"}
GOING = {"status": "in_progress", "conclusion": None, "completed_at": None}
# A run of check-ready again, after canonical-files turned green, that failed.
AGAIN = {"started_at": "2026-12-26T14:12:00Z", "completed_at": "2026-12-26T14:13:00Z"}
SKIPPED = "play-internal"
# play-internal as a job that needs check-ready: that run's failure skips it again.
SKIPPED_AGAIN = {
    "started_at": "2026-12-26T14:13:02Z",
    "completed_at": "2026-12-26T14:13:02Z",
}
# canonical-files green before check-ready started, so no check it read was red.
GREEN_BEFORE = {
    "started_at": "2026-12-26T12:46:31Z",
    "completed_at": "2026-12-26T12:48:03Z",
}


def checks(changes: Changes) -> str:
    """The check runs of quire#1447's head, some of them changed.

    Args:
        changes: the fields to replace, by the name of the check.

    Returns:
        The slurped answer.
    """
    page = first_row(ANSWERS, "check-runs")
    rows = page["check_runs"]
    assert isinstance(rows, list)
    kept: Sequence[Row] = [{**row, **changes.get(row["name"], {})} for row in rows]
    return json.dumps([{"check_runs": kept}])


def runner(case: Case, changes: Changes) -> Writing:
    """A ``gh`` that answers a PR with the check runs of quire#1447's head.

    Each failed run is its job's first attempt, and its log says nothing of a lost
    runner.

    Args:
        case: the PR.
        changes: what is changed of the check runs.

    Returns:
        The runner.
    """
    table = {
        "/annotations": "[[]]",
        "/logs": json.dumps([{"text": "job took 44 s"}]),
        "actions/jobs/": json.dumps([{"run_attempt": 1}]),
        "pulls?state=open": json.dumps([[{"number": case.pr.number}]]),
        **table_of(case),
        "check-runs": checks(changes),
    }
    return Answering(inner=Table(answers=table))


def line(case: Case, changes: Changes) -> str:
    """Read a PR with the check runs of quire#1447's head, and say it as ``census``.

    Args:
        case: the PR.
        changes: what is changed of the check runs.

    Returns:
        Its state and the action the machine takes, after its number.
    """
    texts = hub.fetch(runner(case, changes), REPO, case.pr.number)
    state = viewed(texts, REPO, case.pr.number, View.ACT)
    return census.line(REPO, state).partition(": ")[2]


class TestReadyTurnedGreen(unittest.TestCase):
    """A red check-ready is run again once what it read red is green."""

    def test_every_check_it_reads_turned_green(self) -> None:
        """quire#1447 as it was: its job is run again, not pushed for."""
        found = [line(case, AS_IT_WAS) for case in (RELOCK, REVIEWED)]
        assert_that(found, equal_to(["RECHECK_READY -> RERUN_JOB"] * 2))

    def test_next_names_the_job(self) -> None:
        """``next`` prints the recheck of the job, not the failed check to fix."""
        out = run(cli.main, "next", "--repo", REPO, call=runner(RELOCK, AS_IT_WAS))[1]
        expected = (
            f"none {REPO} RERUN_JOB: PR #1447: recheck {OWN}: run its job {JOB} again\n"
        )
        assert_that(out, equal_to(expected))

    def test_failed_again_since(self) -> None:
        """A run started after the newest green check read the PR as it is: red."""
        found = [line(case, {OWN: AGAIN}) for case in (RELOCK, REVIEWED)]
        assert_that(found, equal_to(["CHECK_RED -> PUSH"] * 2))

    def test_failed_again_and_skipped_a_job(self) -> None:
        """A job skipped since turned no light green: run again, it never ends."""
        changes = {OWN: AGAIN, SKIPPED: SKIPPED_AGAIN}
        found = [line(case, changes) for case in (RELOCK, REVIEWED)]
        assert_that(found, equal_to(["CHECK_RED -> PUSH"] * 2))

    def test_a_check_it_read_running_passed(self) -> None:
        """A check still running when it read the PR and green since counts."""
        found = [line(case, {CANONICAL: GREEN_BEFORE}) for case in (RELOCK, REVIEWED)]
        assert_that(found, equal_to(["RECHECK_READY -> RERUN_JOB"] * 2))

    def test_another_check_still_red(self) -> None:
        """With canonical-files red, that check is the failure, not check-ready."""
        found = [line(case, {CANONICAL: FAILED}) for case in (RELOCK, REVIEWED)]
        assert_that(found, equal_to(["RELOCK_RED -> WAIT", "CHECK_RED -> PUSH"]))

    def test_another_check_cancelled(self) -> None:
        """A cancelled check is red too: its own job is run again first."""
        call = runner(RELOCK, {CANONICAL: CANCELLED})
        out = run(cli.main, "next", "--repo", REPO, call=call)[1]
        expected = (
            f"none {REPO} RERUN_JOB: PR #1447: recheck {CANONICAL}: run its job "
            f"{CANONICAL_JOB} again\n"
        )
        assert_that(out, equal_to(expected))

    def test_another_check_going(self) -> None:
        """A check of another workflow run still going holds no rerun."""
        found = line(RELOCK, {CANONICAL: GOING})
        assert_that(found, equal_to("RECHECK_READY -> RERUN_JOB"))
