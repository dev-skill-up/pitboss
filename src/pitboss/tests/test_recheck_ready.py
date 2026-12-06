"""``recheck-ready``: run a PR's check-ready job again, once its run is done."""

import json
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, equal_to

from pitboss import cli

from . import world
from .cliworld import run
from .doubles import Answering, Table

CheckRow = tuple[int, str, str, int]
OWN_DONE: CheckRow = (5, "check-ready", "completed", 1)
OTHER_DONE: CheckRow = (6, "check", "completed", 1)
RERUN_5 = "repos/o/r/actions/jobs/5/rerun"


def check_runs(*each: CheckRow) -> str:
    """The check runs of a head, each with its check suite.

    Args:
        *each: id, name, status, suite; the statuses ``skipped`` and
            ``cancelled`` are a completed run of that conclusion.

    Returns:
        The slurped answer.
    """
    ended = {
        "completed": ("completed", "failure"),
        "skipped": ("completed", "skipped"),
        "cancelled": ("completed", "cancelled"),
    }
    rows = [
        dict(zip(("status", "conclusion"), ended.get(s, (s, None))))
        | {"id": i, "name": n, "check_suite": {"id": suite}}
        for i, n, s, suite in each
    ]
    return json.dumps([{"check_runs": rows}])


def reran(wrote: Sequence[Sequence[str]]) -> Sequence[str]:
    """Say which jobs were run again.

    Args:
        wrote: the writes.

    Returns:
        The path of each.
    """
    return [w[-1] for w in wrote]


def said(out: str) -> str:
    """Say the state and action the command printed.

    Args:
        out: what it printed.

    Returns:
        ``STATE -> ACTION``.
    """
    return out.split(":")[1].strip()


def recheck(
    checks: str, *argv: str, raises: bool = False
) -> tuple[int, str, Sequence[Sequence[str]]]:
    """Run ``recheck-ready`` on PR 3 with some check runs.

    Args:
        checks: the check runs of its head.
        *argv: more arguments.
        raises: whether a write fails.

    Returns:
        The exit status, what it printed and what it wrote.
    """
    table = {"check-runs": checks, "pulls/3": world.pull()}
    call = Answering(inner=Table(answers=table), raises=raises)
    code, out = run(cli.main, "recheck-ready", "o/r", "3", *argv, call=call)
    return code, out, call.written


def reported(checks: str, state: str) -> None:
    """Assert that ``recheck-ready`` runs nothing again and only reports a state.

    Args:
        checks: the check runs of the head.
        state: the state it must print.
    """
    code, out, wrote = recheck(checks)
    assert_that((code, wrote), equal_to((0, [])))
    assert_that(said(out), equal_to(f"{state} -> REPORT"))


class TestRecheckReady(unittest.TestCase):
    """Recheck ready."""

    def test_finished(self) -> None:
        """The job of a finished run is run again, and nothing else."""
        code, out, wrote = recheck(check_runs(OWN_DONE, OTHER_DONE))
        assert_that(code, equal_to(0))
        assert_that(
            out.split(":")[1].strip(), equal_to("RECHECK_FINISHED -> RERUN_JOB")
        )
        assert_that(reran(wrote), equal_to(["repos/o/r/actions/jobs/5/rerun"]))

    def test_run_not_done(self) -> None:
        """While another job of its run is not done, nothing is run."""
        busy = (6, "check", "in_progress", 1)
        code, out, wrote = recheck(check_runs(OWN_DONE, busy))
        assert_that((code, wrote), equal_to((0, [])))
        assert_that(said(out), equal_to("RECHECK_RUNNING -> REPORT"))

    def test_newer_run_queued(self) -> None:
        """The newest run of the job decides: a queued one is not done."""
        queued = (9, "check-ready", "queued", 2)
        reported(check_runs(OWN_DONE, OTHER_DONE, queued), "RECHECK_RUNNING")

    def test_other_runs_do_not_hold_it(self) -> None:
        """A job not done in another run does not hold the job's own run."""
        elsewhere = (7, "e2e", "in_progress", 3)
        code, _, wrote = recheck(check_runs(OWN_DONE, elsewhere))
        assert_that(reran(wrote), equal_to(["repos/o/r/actions/jobs/5/rerun"]))
        assert_that(code, equal_to(0))

    def test_missing(self) -> None:
        """A head with no run of the job has nothing to run again."""
        code, out, wrote = recheck(check_runs(OTHER_DONE))
        assert_that((code, wrote), equal_to((0, [])))
        assert_that(said(out), equal_to("RECHECK_MISSING -> REPORT"))

    def test_skipped(self) -> None:
        """A job its done run skipped is not run again: a rerun keeps the run's event.

        pitboss#614: on bats-lang/quire#1349, a draft when its run started, each
        rerun of ``check-ready`` was skipped again, and ``recheck-ready`` said Done.
        """
        skipped = (5, "check-ready", "skipped", 1)
        code, out, wrote = recheck(check_runs(skipped, OTHER_DONE))
        assert_that((code, wrote), equal_to((0, [])))
        assert_that(said(out), equal_to("RECHECK_SKIPPED -> REPORT"))

    def test_skipped_run_not_done(self) -> None:
        """A skipped job whose run is not done is running: the run is read first."""
        skipped = (5, "check-ready", "skipped", 1)
        busy = (6, "check", "in_progress", 1)
        code, out, wrote = recheck(check_runs(skipped, busy))
        assert_that((code, wrote), equal_to((0, [])))
        assert_that(said(out), equal_to("RECHECK_RUNNING -> REPORT"))

    def test_newer_run_without_the_job_yet(self) -> None:
        """A newer run of the workflow that has not made the job hides the old one.

        The old run's job is not run again (keyword: superseded-runs).
        """
        newer = (9, "check", "in_progress", 2)
        reported(check_runs(OWN_DONE, OTHER_DONE, newer), "RECHECK_MISSING")

    def test_skipped_sibling(self) -> None:
        """Only the job's own newest run's conclusion decides, not a sibling's."""
        sibling = (6, "check", "skipped", 1)
        code, out, wrote = recheck(check_runs(OWN_DONE, sibling))
        assert_that(said(out), equal_to("RECHECK_FINISHED -> RERUN_JOB"))
        assert_that((code, reran(wrote)), equal_to((0, [RERUN_5])))

    def test_cancelled(self) -> None:
        """A cancelled job in a done run is run again (pitboss#614's own case)."""
        cancelled = (5, "check-ready", "cancelled", 1)
        code, out, wrote = recheck(check_runs(cancelled, OTHER_DONE))
        assert_that(said(out), equal_to("RECHECK_FINISHED -> RERUN_JOB"))
        assert_that((code, reran(wrote)), equal_to((0, [RERUN_5])))

    def test_completed_without_conclusion(self) -> None:
        """A completed run with no conclusion cannot be read."""
        bare = {"id": 5, "name": "check-ready", "status": "completed"}
        ended = [bare | {"conclusion": None, "check_suite": {"id": 1}}]
        code, out, wrote = recheck(json.dumps([{"check_runs": ended}]))
        assert_that((code, wrote), equal_to((1, [])))
        assert_that(out.startswith("o/r#3: "), equal_to(True))
        assert_that("conclusion" in out, equal_to(True))

    def test_job_named(self) -> None:
        """``--job`` names the job."""
        _, _, wrote = recheck(check_runs(OWN_DONE, OTHER_DONE), "--job", "check")
        assert_that(reran(wrote), equal_to(["repos/o/r/actions/jobs/6/rerun"]))

    def test_unparseable(self) -> None:
        """A check run with no suite cannot be read."""
        rows = json.dumps([{"check_runs": [{"id": 5, "name": "check-ready"}]}])
        code, out, wrote = recheck(rows)
        assert_that((code, wrote), equal_to((1, [])))
        assert_that(out.startswith("o/r#3: "), equal_to(True))

    def test_failed_rerun(self) -> None:
        """A rerun GitHub refuses fails the command."""
        code, _, _ = recheck(check_runs(OWN_DONE, OTHER_DONE), raises=True)
        assert_that(code, equal_to(1))
