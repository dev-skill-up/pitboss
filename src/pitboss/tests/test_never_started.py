"""A queued run GitHub never started is its own state, not runner backlog (#600)."""

import datetime
import unittest
from collections.abc import Mapping

import pitboss.pressure_states as ps
from pitboss import machine, runners, unstarted
from pitboss.kinds import Action as Verb, Tag

from . import workflow_answers as answers
from .cliworld import fake
from .patterns import same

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
}


def read_at(table: Mapping[str, str], now: datetime.datetime) -> runners.Reading:
    """Read the runners of a repository whose runs are the answers.

    Args:
        table: the answers for the runs, by path.
        now: the time.

    Returns:
        What was read.
    """
    return runners.read(fake(runs=table), "o/r", now)


class TestNeverStarted(unittest.TestCase):
    """A queued run GitHub never started is its own state, and no backlog."""

    def test_the_real_run_is_never_started_and_the_runners_are_clear(self) -> None:
        """Run 46930144052: queued, no job, its head's other runs completed."""
        same(
            read_at(answers.REAL_DEAD, answers.DEAD_AT),
            runners.Reading(pressure=ps.Clear(), never_started=(NEVER,)),
        )

    def test_its_rule_is_a_report_and_holds_nothing(self) -> None:
        """The machine reports it; only the state of the runners holds writes."""
        same(machine.next_rule(NEVER).do, Verb.REPORT)
        same(machine.next_rule(unstarted.Waiting(age=answers.HOURS)).do, Verb.REPORT)
        same(Tag.RUN_NEVER_STARTED in machine.PRESSING, False)

    def test_the_same_run_before_the_bound_waits(self) -> None:
        """Ten minutes after its attempt began, not yet: it is a backlog item."""
        began = datetime.datetime.fromisoformat("2026-12-02T17:27:37+00:00")
        early = began + unstarted.NEVER_STARTED_AFTER - datetime.timedelta(seconds=1)
        got = read_at(answers.REAL_DEAD, early)
        same(got.never_started, ())
        same(got.pressure.tag, Tag.PRESSURE_BACKLOG)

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
        same((got.pressure, [x.run for x in got.never_started]), (ps.Clear(), [5]))

    def test_the_jobs_are_read_only_for_a_run_whose_head_completed_one(self) -> None:
        """A head is asked once; with no completed run, the jobs are not read."""
        call = fake(runs={**ONE_OLD, answers.FINISHED: "[]"})
        runners.read(call, "o/r", answers.NOW)
        same(
            [c[-1] for c in answers.runs_asked(call)][2:],
            [f"repos/o/r/actions/runs?{answers.FINISHED}&per_page=100"],
        )
