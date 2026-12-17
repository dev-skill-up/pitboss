"""A queued run GitHub never started is its own state, not runner backlog (#600)."""

import datetime
import unittest
from collections.abc import Mapping, Sequence

import pitboss.pressure_states as ps
from pitboss import machine, runners, unstarted
from pitboss import kinds
from pitboss.kinds import Tag

from . import workflow_answers as answers
from .cliworld import fake
from .patterns import same
from .rulings import waits_on

NEVER = unstarted.NeverStarted(
    run=46930144052,
    name="check",
    head=answers.HEAD,
    age=datetime.timedelta(hours=2, minutes=39, seconds=23),
)
ONE_OLD = {
    "status=queued": answers.rows((5, "pull_request", answers.OLDEST)),
    answers.FINISHED: answers.answer_of("finished"),
    "runs/5/jobs": answers.jobs(),
}
ONE = ps.Backlog(runs=1, running=0, oldest_age=answers.HOURS)
WAITING: Mapping[str, Mapping[str, str]] = {
    "its jobs wait for a runner": {**ONE_OLD, "runs/5/jobs": answers.jobs("queued")},
    "no run of its head has completed": {**ONE_OLD, answers.FINISHED: "[]"},
    "its jobs are all queued": {
        **ONE_OLD,
        "runs/5/jobs": answers.jobs("queued", "queued", "queued"),
    },
}
# A queued run a runner took jobs of (pitboss#724, keyword: taken): quire run
# 50014593427 had jobs in progress and queued behind its matrix's max-parallel.
TAKEN: Mapping[str, Sequence[str]] = {
    "a job in progress, the others queued": ("in_progress", "queued", "queued"),
    "a job completed, the others queued": ("completed", "queued"),
}


WAITS: Mapping[bool, Sequence[str]] = {True: ("queued",), False: ()}


def backlog(count: int) -> Mapping[str, str]:
    """A backlog of runs of distinct heads, each head with a completed run.

    Run 1 began first and has no job; every other run has a queued job.

    Args:
        count: how many runs are queued.

    Returns:
        The answers, by path.
    """
    start = datetime.datetime.fromisoformat("2026-11-30T18:00:00+00:00")
    made = [(start + datetime.timedelta(minutes=n)).isoformat() for n in range(count)]
    queued = [
        answers.one_run(n + 1, "pull_request", made[n], head=f"h{n + 1}")
        for n in range(count)
    ]
    table = {"status=queued": answers.page("workflow_runs", queued)}
    for n in range(1, count + 1):
        table[f"head_sha=h{n}&"] = answer_of_finished()
        table[f"runs/{n}/jobs"] = answers.jobs(*WAITS[n > 1])
    return table


def answer_of_finished() -> str:
    """The real completed runs of a head.

    Returns:
        The answer.
    """
    return answers.answer_of("finished")


def read_at(table: Mapping[str, str], now: datetime.datetime) -> runners.Reading:
    """Read the runners of a repository whose runs are the answers.

    Args:
        table: the answers for the runs, by path.
        now: the time.

    Returns:
        What was read.
    """
    return runners.read(fake(runs=table), "o/r", now)


def read_asking(table: Mapping[str, str]) -> tuple[runners.Reading, Sequence[str]]:
    """Read the runners at ``NOW``, and say which runs were asked for.

    Args:
        table: the answers for the runs, by path.

    Returns:
        What was read, and the path of each call for runs.
    """
    call = fake(runs=table)
    got = runners.read(call, "o/r", answers.NOW)
    return got, [c[-1] for c in answers.runs_asked(call)]


class TestNeverStarted(unittest.TestCase):
    """A queued run GitHub never started is its own state, and no backlog."""

    def test_the_real_run_is_never_started_and_the_runners_are_clear(self) -> None:
        """Run 46930144052: queued, no job, its head's other runs completed."""
        same(
            read_at(answers.REAL_DEAD, answers.DEAD_AT),
            runners.Reading(pressure=None, never_started=(NEVER,)),
        )

    def test_its_rule_is_a_wait_and_holds_nothing(self) -> None:
        """The machine waits on a new head; only the runners' state holds writes."""
        waits_on(NEVER, kinds.Awaited.NEW_HEAD)
        waits_on(unstarted.Waiting(age=answers.HOURS), kinds.Awaited.RUNNERS)
        same(Tag.RUN_NEVER_STARTED in machine.PRESSING, False)

    def test_the_same_run_before_the_bound_waits(self) -> None:
        """Ten minutes after its attempt began, not yet: it is a backlog item."""
        began = datetime.datetime.fromisoformat("2026-12-02T17:27:37+00:00")
        early = began + unstarted.NEVER_STARTED_AFTER - datetime.timedelta(seconds=1)
        got = read_at(answers.REAL_DEAD, early)
        same(got.never_started, ())
        same(getattr(got.pressure, "tag", None), Tag.PRESSURE_BACKLOG)

    def test_a_run_that_waits_for_a_runner_stays_a_backlog_item(self) -> None:
        """Queued jobs, or no completed run of its head: a Backlog as before."""
        for name, table in WAITING.items():
            with self.subTest(name):
                same(read_at(table, answers.NOW), runners.Reading(pressure=ONE))

    def test_a_run_with_no_job_whose_head_completed_a_run_never_started(
        self,
    ) -> None:
        """Past the bound, no job, a completed run of its head: never started."""
        got = read_at(ONE_OLD, answers.NOW)
        same(got.pressure, None)
        same(got.never_started[0].run, 5)

    def test_the_jobs_are_read_only_for_a_run_whose_head_completed_one(self) -> None:
        """A head is asked once; with no completed run, the jobs are not read."""
        _, asked = read_asking({**ONE_OLD, answers.FINISHED: "[]"})
        same(asked[2:], [f"repos/o/r/actions/runs?{answers.FINISHED}&per_page=100"])

    def test_a_backlog_of_distinct_heads_asks_a_bounded_number_of_calls(
        self,
    ) -> None:
        """97 runs of 97 heads that each completed a run: 12 calls, not 196.

        The dead run began first, so it is found; the rest are the backlog.
        """
        got, asked = read_asking(backlog(97))
        same(len(asked), 12)
        same(len(got.never_started), 1)
        same(got.never_started[0].run, 1)
        age = datetime.timedelta(hours=5, minutes=13)
        same(got.pressure, ps.Backlog(runs=96, running=0, oldest_age=age))


class TestTaken(unittest.TestCase):
    """A queued run a runner took jobs of is no backlog (pitboss#724)."""

    def test_a_job_in_progress_or_completed_makes_the_runners_clear(self) -> None:
        """Its matrix waits on its own concurrency, not on a runner."""
        for name, statuses in TAKEN.items():
            with self.subTest(name):
                table = {**ONE_OLD, "runs/5/jobs": answers.jobs(*statuses)}
                same(read_at(table, answers.NOW), runners.Reading(pressure=None))

    def test_the_real_run_whose_matrix_runs_makes_the_runners_clear(self) -> None:
        """quire run 50014593427: queued, 5 jobs completed, 4 in progress, 16 queued."""
        got = read_at(answers.REAL_TAKEN, answers.TAKEN_AT)
        same(got, runners.Reading(pressure=None))
