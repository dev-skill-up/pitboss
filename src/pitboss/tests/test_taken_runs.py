"""A queued run with a job in progress is a run in progress (pitboss#724, taken).

bats-lang/quire run 50014593427 (workflow ``mutation``, a schedule) was listed by
GitHub as ``queued`` while 4 of its jobs ran: its matrix waited on its own
``max-parallel``, not on a runner. It was read as ``Backlog(1, 0, ...)`` and held
every merge of quire. A completed job says nothing of a runner (a job skipped by its
``if:`` is completed with none), so only a job in progress counts.
"""

import unittest
from collections.abc import Mapping, Sequence

from pitboss import runners

from . import workflow_answers as answers
from .cliworld import fake
from .patterns import same

JobRow = Mapping[str, object]
SKIPPED: JobRow = {"status": "completed", "conclusion": "skipped", "runner_id": None}
RAN: JobRow = {"status": "completed", "conclusion": "success", "runner_id": 7}


def job_of(status: str) -> JobRow:
    """A job of a status, with no more said of it.

    Args:
        status: its status.

    Returns:
        The job.
    """
    return {"status": status}


def reading(
    ids: Sequence[int], each: Mapping[int, Sequence[JobRow]]
) -> runners.Reading:
    """Read the runners when old queued runs of one head have these jobs.

    Args:
        ids: the queued runs, each a ``pull_request`` begun at ``OLDEST``.
        each: the jobs of each run.

    Returns:
        What was read at ``NOW``.
    """
    table = dict.fromkeys([answers.FINISHED], answers.answer_of("finished"))
    table["status=queued"] = answers.rows(
        *[(n, "pull_request", answers.OLDEST) for n in ids]
    )
    for n, found in each.items():
        table[f"runs/{n}/jobs"] = answers.page("jobs", list(found))
    return runners.read(fake(runs=table), "o/r", answers.NOW)


def one(found: Sequence[JobRow]) -> runners.Reading:
    """Read the runners when one old queued run has these jobs.

    Args:
        found: its jobs.

    Returns:
        What was read.
    """
    return reading([5], {5: found})


def waits(runs: int) -> runners.Reading:
    """The reading of a backlog of old runs, none in progress.

    Args:
        runs: how many wait.

    Returns:
        The reading.
    """
    counts = runners.Counts(jobs=0, runs=runs, running=0, oldest_age=answers.HOURS)
    return runners.Reading(pressure=runners.as_backlog(counts))


CLEAR = runners.Reading(pressure=None)
CASES: Mapping[str, tuple[Sequence[JobRow], runners.Reading]] = {
    "a job in progress, the others queued": (
        [job_of("in_progress"), job_of("queued"), job_of("queued")],
        CLEAR,
    ),
    "a job completed by a runner, the others queued": (
        [RAN, job_of("queued")],
        waits(1),
    ),
    "a job skipped with no runner, the others queued": (
        [SKIPPED, job_of("queued")],
        waits(1),
    ),
    "every job queued": ([job_of("queued")] * 3, waits(1)),
}


class TestTaken(unittest.TestCase):
    """Only a job in progress says a runner is busy with a queued run."""

    def test_each_case_reads_as_it_should(self) -> None:
        """In progress is clear; completed or skipped with others queued waits."""
        for name, (found, wanted) in CASES.items():
            with self.subTest(name):
                same(one(found), wanted)

    def test_a_running_queued_run_counts_as_a_run_in_progress(self) -> None:
        """Another run that waits is no backlog while a runner is busy with one."""
        each = {5: [job_of("in_progress"), job_of("queued")], 6: [job_of("queued")]}
        same(reading([5, 6], each), CLEAR)

    def test_the_real_run_whose_matrix_runs_makes_the_runners_clear(self) -> None:
        """quire run 50014593427: queued, 5 jobs completed, 4 in progress, 16 queued."""
        got = runners.read(fake(runs=answers.REAL_TAKEN), "o/r", answers.TAKEN_AT)
        same(got, CLEAR)
