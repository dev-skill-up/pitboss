"""A run is read whatever list GitHub has it in (pitboss#765, listing-lag).

GitHub's ``?status=`` filter follows a run's status some seconds late, so a run whose
status just changed can be in neither the queued list nor the list in progress, or in
the wrong one. It was then not counted, and ``pressure`` said Clear while jobs waited.
The unfiltered list held the run in each of 458 polling rounds of bats-lang/quire.
"""

import json
import unittest
from collections.abc import Mapping

import pitboss.pressure_states as ps
from pitboss import runners

from . import workflow_answers as answered
from .cliworld import fake
from .patterns import same
from .workflow_answers import HEAD, OLDEST, jobs, one_run, rows

QUEUED = "status=queued"
RUNNING = "status=in_progress"
NEWEST = "actions/runs?per_page=100"


def newest(*each: tuple[int, str, str]) -> str:
    """The newest runs, as ``gh api`` gives one page that is not slurped.

    Args:
        *each: the id, the event and the status of each run, made at ``OLDEST``.

    Returns:
        The answer.
    """
    found = [
        {**one_run(n, event, OLDEST), "status": status} for n, event, status in each
    ]
    return json.dumps({"total_count": len(found), "workflow_runs": found})


GROUP = rows((11, "merge_group", OLDEST))
GROUP_RUNNING = rows((11, "merge_group", OLDEST), status="in_progress")
PUSH = rows((5, "push", OLDEST))
TWO_WAIT = {"runs/11/jobs": jobs("queued", "queued")}
BACKLOG = ps.Backlog(runs=1, running=0, oldest_age=answered.HOURS)

LAGGING: Mapping[str, tuple[Mapping[str, str], ps.Pressure | None]] = {
    "a merge queue run with 2 queued jobs, in neither list": (
        {NEWEST: newest((11, "merge_group", "queued")), **TWO_WAIT},
        ps.Queue(jobs=2),
    ),
    "a push run that waits with none running, in neither list": (
        {NEWEST: newest((5, "push", "queued"))},
        BACKLOG,
    ),
    "a push run waits, and the run in progress is in neither list": (
        {
            QUEUED: PUSH,
            NEWEST: newest((6, "push", "in_progress"), (5, "push", "queued")),
        },
        None,
    ),
    "a merge queue run in both lists": (
        {QUEUED: GROUP, RUNNING: GROUP_RUNNING, **TWO_WAIT},
        ps.Queue(jobs=2),
    ),
    "a run in progress that is still in the queued list": (
        {QUEUED: PUSH, NEWEST: newest((5, "push", "in_progress"))},
        None,
    ),
    "a completed run that is still in the queued list": (
        {QUEUED: PUSH, NEWEST: newest((5, "push", "completed"))},
        None,
    ),
    "a queued run that is still in the list in progress": (
        {
            RUNNING: rows((5, "push", OLDEST), status="in_progress"),
            NEWEST: newest((5, "push", "queued")),
        },
        BACKLOG,
    ),
}


def read(table: Mapping[str, str]) -> runners.Reading:
    """Read the runners of a repository whose runs are the answers.

    Args:
        table: the answers for the runs, by path.

    Returns:
        What was read at ``NOW``.
    """
    return runners.read(fake(runs=table), "o/r", answered.NOW)


def of_head(found: str) -> runners.Reading:
    """Read an old queued run of no job, whose head's completed list is empty.

    Args:
        found: the runs of its head, not by status.

    Returns:
        What was read.
    """
    table = {
        QUEUED: PUSH,
        f"head_sha={HEAD}&status=completed": "[]",
        f"head_sha={HEAD}": found,
        "runs/5/jobs": jobs(),
    }
    return read(table)


class TestListingLag(unittest.TestCase):
    """The state is the runs' own, not that of the list GitHub has them in."""

    def test_each_run_is_read_once_by_its_newest_status(self) -> None:
        """In neither list, in both or in the wrong one, a run counts as it is."""
        for name, (table, wanted) in LAGGING.items():
            with self.subTest(name):
                same(read(table).pressure, wanted)

    def test_a_run_older_than_the_newest_page_is_still_read(self) -> None:
        """The lists by status hold the runs the newest page has no room for."""
        old = {QUEUED: GROUP, NEWEST: newest((90, "push", "completed")), **TWO_WAIT}
        same(read(old).pressure, ps.Queue(jobs=2))

    def test_the_newest_runs_are_one_page_read_last(self) -> None:
        """One page and no more, after the lists; a finished run's jobs are not read."""
        call = fake(runs={NEWEST: newest((11, "merge_group", "completed"))})
        runners.read(call, "o/r", answered.NOW)
        asked = answered.runs_asked(call)
        same((len(asked), asked[-1]), (3, ["api", f"repos/o/r/{NEWEST}"]))

    def test_newest_runs_that_are_no_runs_are_unparseable(self) -> None:
        """What cannot be read is said as such, not left out."""
        got = read({NEWEST: "x", QUEUED: PUSH})
        same(getattr(got.pressure, "field", None), "json")

    def test_a_head_s_completed_run_is_read_before_its_list_has_it(self) -> None:
        """A run never started is no backlog though the completed list lags."""
        got = of_head(answered.answer_of("finished"))
        same((got.pressure, [x.run for x in got.never_started]), (None, [5]))

    def test_a_head_whose_runs_have_not_completed_has_completed_none(self) -> None:
        """Only a completed run of its head says a run was never started."""
        same(of_head(PUSH).pressure, BACKLOG)
