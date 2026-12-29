"""A draft whose dispatched e2e run is not done waits for it (pitboss#767).

bats-lang/quire#1580, a draft approved for its e2e run, as GitHub answered every call
``hub.fetch`` makes on 2026-12-29T06:51Z (``data/bats-lang/quire/1580``). Its head had
three ``workflow_dispatch`` runs, started by ``act`` within 90 seconds: 52466186185 in
progress, 52466262525 cancelled by the workflow's concurrency and 52466369006 pending.
``act`` read it as ``DRAFT_NEEDS_E2E`` and dispatched a fourth.
"""

import json
import unittest
from collections.abc import Mapping, Sequence

from hamcrest import assert_that, contains_string, equal_to

from pitboss import cli, hub, kinds, learn, machine
from pitboss.kinds import Action, Awaited

from . import noted
from .cliworld import run
from .doubles import Answering, Table, Writing
from .real import Row, recorded
from .readyworld import viewed
from .views import View
from .workflow_answers import page

QUIRE = "bats-lang/quire"
ANSWERS = recorded(QUIRE, 1580)
HEAD = "79923cc310f8a7a61754668fc6e70fa2a5cb2fbf"
DISPATCHED = f"repos/{QUIRE}/{learn.DISPATCHED.format(HEAD)}"
CHECKS = f"repos/{QUIRE}/commits/{HEAD}/check-runs"
LIVE = 52466186185
LATER = LIVE + 1
End = tuple[str, str | None]  # a run's status and its conclusion
GREEN: End = ("completed", "success")
RED: End = ("completed", "failure")
RUNNING: End = ("in_progress", None)
QUEUED: End = ("queued", None)
# What is read of a failed job: a first attempt whose own step failed.
OF_A_FAILURE = {
    "/annotations": "[[]]",
    "/logs": noted.FAILED_LOG,
    "/actions/jobs/": noted.FIRST,
}


def rows_of(path: str, name: str) -> Sequence[Row]:
    """Read the rows GitHub answered for a path.

    Args:
        path: the path.
        name: what its pages hold.

    Returns:
        The rows of every page.
    """
    return [row for each in json.loads(ANSWERS[path]) for row in each[name]]


def dispatched(runs: Mapping[int, End]) -> str:
    """The dispatched runs of the head, each the live run with another end.

    Args:
        runs: each run's end, by its id.

    Returns:
        The slurped answer.
    """
    live = next(r for r in rows_of(DISPATCHED, "workflow_runs") if r["id"] == LIVE)
    found = [
        {**live, "id": number, "status": status, "conclusion": said}
        for number, (status, said) in runs.items()
    ]
    return page("workflow_runs", found)


def job(run_id: int, end: End, group: str = "perf") -> Row:
    """One e2e job of a workflow run, as a check run of the head.

    Args:
        run_id: the run.
        end: the job's status and conclusion.
        group: the e2e group.

    Returns:
        The check run; a later run's has a higher id and a suite of its own.
    """
    status, said = end
    return {
        "id": run_id,
        "name": f"e2e ({group})",
        "status": status,
        "conclusion": said,
        "started_at": "2026-12-29T06:45:00Z",
        "completed_at": "2026-12-29T06:50:00Z",
        "details_url": f"https://github.com/{QUIRE}/actions/runs/{run_id}/job/{run_id}",
        "check_suite": {"id": run_id},
    }


def world_of(runs: Mapping[int, End], *jobs: Row) -> Mapping[str, str]:
    """The answers of quire#1580 with other dispatched runs and their jobs.

    Args:
        runs: each dispatched run's end, by its id.
        *jobs: the jobs that take the place of the live run's.

    Returns:
        Each answer, by its path.
    """
    own = [
        row
        for row in rows_of(CHECKS, "check_runs")
        if f"/runs/{LIVE}/" not in str(row["details_url"])
    ]
    checks = page("check_runs", [*own, *jobs])
    return {**ANSWERS, DISPATCHED: dispatched(runs), CHECKS: checks}


def gh_of(answers: Mapping[str, str]) -> Writing:
    """A ``gh`` that gives the recorded answers and remembers its writes.

    Args:
        answers: each answer, by its path; the longest path that fits is taken.

    Returns:
        The runner.
    """
    kept = {path: answers[path] for path in sorted(answers, key=len, reverse=True)}
    return Answering(inner=Table(answers={**kept, **OF_A_FAILURE}))


def step_of(answers: Mapping[str, str]) -> kinds.Do | Awaited:
    """Name the step the machine gives quire#1580.

    Args:
        answers: each answer, by its path.

    Returns:
        The action, or what a wait waits for.
    """
    texts = hub.fetch(gh_of(answers), QUIRE, 1580)
    do = machine.next_rule(viewed(texts, QUIRE, 1580, View.ACT)).do
    return do.on if isinstance(do, kinds.Wait) else do


# What is true of the head, its answers, and the step they give.
STEPS: Sequence[tuple[str, Mapping[str, str], Action | Awaited]] = [
    ("the recorded answers", ANSWERS, Awaited.CHECK_RUN),
    *[
        (f"one run, {x}, no job yet", world_of({LIVE: (x, None)}), Awaited.CHECK_RUN)
        for x in ("queued", "in_progress", "waiting", "requested", "pending")
    ],
    (
        "a green group of an older run, and a newer run",
        world_of({LIVE: GREEN, LATER: QUEUED}, job(LIVE, GREEN)),
        Awaited.CHECK_RUN,
    ),
    (
        "one green group of the run itself, another still running",
        world_of({LIVE: RUNNING}, job(LIVE, GREEN), job(LIVE, RUNNING, "reader")),
        Awaited.CHECK_RUN,
    ),
    (
        "the run dispatched again after a failed one (#728), no job of it yet",
        world_of({LIVE: RED, LATER: QUEUED}, job(LIVE, RED)),
        Awaited.CHECK_RUN,
    ),
    ("a status GitHub does not name", world_of({LIVE: ("odd", None)}), Action.FILE_BUG),
    ("no dispatched run", world_of({}), Action.DISPATCH),
    ("one failed run (#728)", world_of({LIVE: RED}, job(LIVE, RED)), Action.DISPATCH),
    (
        "two failed runs",
        world_of({LIVE: RED, LATER: RED}, job(LATER, RED)),
        Action.PUSH,
    ),
    ("one green run", world_of({LIVE: GREEN}, job(LIVE, GREEN)), Action.UNDRAFT),
    (
        "a failed check of no dispatched run, and a dispatched run in progress",
        world_of({LIVE: RUNNING}, job(1, RED)),
        Action.PUSH,
    ),
]


class TestDispatchedRun(unittest.TestCase):
    """A dispatched run that is not done is waited for; then the step is as before."""

    def test_each_step(self) -> None:
        """Each head of the table gives its step."""
        for said, answers, step in STEPS:
            with self.subTest(said):
                assert_that(step_of(answers), equal_to(step))

    def test_act_dispatches_nothing(self) -> None:
        """``act`` on the recorded answers says it waits and writes nothing."""
        call = gh_of(ANSWERS)
        _, out = run(cli.main, "act", QUIRE, "1580", call=call)
        assert_that(call.written, equal_to([]))
        assert_that(out, contains_string("Waiting("))
