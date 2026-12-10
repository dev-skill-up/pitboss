"""A red ``check-ready`` of a PR with auto-merge on and no queue entry (pitboss#660).

GitHub does not enqueue a PR whose required check is red, so auto-merge on is not
the merge queue having the PR (keyword: merge-queue-entry). quire#1375 (real,
``data/``): plan-checked, reviewed and approved at its head by 18:43:55Z, auto-merge
on, its base keeps a merge queue and no queue branch of it exists. Its job
``check-ready`` failed in a done workflow run that started after the review, as job
148497610042 had (started 17:24:32Z, after the review of 16:57:16Z of the head then),
so the run read the PR as it is and no review is behind it: only a run of the job
again can turn it green. Each case gives it the check runs of that shape.

The files of the real PR are read as ``unmarked`` (a .md line added is no approval,
pitboss#635).
"""

import json
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, equal_to

from pitboss import census, cli, hub, parse
from pitboss import facet_types as fc

from . import world
from .cliworld import run
from .doubles import Answering, Table
from .readyworld import Case, table_of
from .real import read_answers, unmarked
from .shapes import ENTRY

PR = unmarked(read_answers("bats-lang/quire", 1375))
OPEN = {"state": "open", "merged": False, "merged_at": None}
# What GitHub answers in a PR's ``auto_merge`` once it is enabled.
AUTO_MERGE = {"enabled_by": {"login": "moshez"}, "merge_method": "merge"}
ENABLED = Case(pr=PR, pull={**OPEN, "auto_merge": AUTO_MERGE})
DISABLED = Case(pr=PR, pull={**OPEN, "auto_merge": None})
HELD = Case(
    pr=PR,
    pull={**OPEN, "auto_merge": AUTO_MERGE, "labels": [{"name": "hold"}]},
)
JOB = 148497610042
# A check run: its name, status and conclusion.
Row = tuple[str, str, str | None]
RED_READY: Sequence[Row] = (
    ("check", "completed", "success"),
    ("android / build-android", "completed", "success"),
    ("android / smoke-test", "completed", "success"),
    ("plan", "completed", "success"),
    ("check-ready", "completed", "failure"),
)
LINE = "bats-lang/quire#1375: {} -> {}"


def checks(rows: Sequence[Row], started: str) -> str:
    """Check runs of one workflow run, ``check-ready`` the job that started at a time.

    Args:
        rows: each run.
        started: when the job ``check-ready`` started.

    Returns:
        The slurped answer.
    """
    page = json.loads(world.checks(*rows))[0]
    for each in page["check_runs"]:
        if each["name"] == "check-ready":
            each.update({"id": JOB, "started_at": started})
    return json.dumps([page])


def runner(case: Case, queue: str, started: str) -> hub.Runner:
    """A ``gh`` that answers quire#1375 with the red ``check-ready``.

    Args:
        case: the PR and its changes.
        queue: its merge queue branches.
        started: when the job ``check-ready`` started.

    Returns:
        The runner.
    """
    table = {
        **table_of(case),
        "matching-refs": queue,
        "check-runs": checks(RED_READY, started),
    }
    return Answering(inner=Table(answers=table))


def census_line(
    case: Case,
    queue: str = "[[]]",
    started: str = "2026-12-09T19:00:00Z",
    sight: fc.Sight = fc.Sight.WHOLE,
) -> str:
    """Read quire#1375 as it is, and say it as ``census`` does.

    Args:
        case: the PR and its changes.
        queue: its merge queue branches.
        started: when the job ``check-ready`` started.
        sight: what of it is looked at.

    Returns:
        Its state and the action the machine takes.
    """
    texts = hub.fetch(runner(case, queue, started), PR.repo, PR.number)
    state = parse.pull(texts, PR.repo, PR.number, parse.Gates(sight=sight))
    return census.line(PR.repo, state)


class TestQueuedRedReady(unittest.TestCase):
    """auto-merge on is not a queue entry: the red job is run again."""

    def test_states(self) -> None:
        """Each case of quire#1375 with ``check-ready`` red, and what it is.

        Auto-merge on and no queue branch: the job is run again, after the review
        as before it, and a hold holds that. A queue branch of the PR, or no
        auto-merge: a failed run after the review stands.
        """
        found = [
            census_line(ENABLED),
            census_line(ENABLED, started="2026-12-09T17:24:32Z"),
            census_line(HELD),
            census_line(ENABLED, queue=ENTRY),
            census_line(DISABLED),
        ]
        again = LINE.format("RECHECK_READY", "RERUN_JOB")
        red = LINE.format("CHECK_RED", "PUSH")
        expected = [again, again, LINE.format("HELD", "WAIT"), red, red]
        assert_that(found, equal_to(expected))

    def test_check_ready_reads_it_the_same_way(self) -> None:
        """The command ``check-ready`` prints the state the sweep reads (pitboss#660).

        It reads no failed run of its own for a PR with a queue branch or with
        auto-merge off, as before: QUEUED and QUEUEABLE.
        """
        found = [
            census_line(case, queue, sight=fc.Sight.WITHOUT_CI)
            for case, queue in ((ENABLED, "[[]]"), (ENABLED, ENTRY), (DISABLED, "[[]]"))
        ]
        expected = [
            LINE.format("RECHECK_READY", "RERUN_JOB"),
            LINE.format("QUEUED", "WAIT"),
            LINE.format("QUEUEABLE", "ENQUEUE"),
        ]
        assert_that(found, equal_to(expected))

    def test_the_command_prints_the_recheck(self) -> None:
        """``pitboss check-ready bats-lang/quire 1375`` names the job to run again."""
        call = runner(ENABLED, "[[]]", "2026-12-09T19:00:00Z")
        code, out = run(cli.main, "check-ready", PR.repo, str(PR.number), call=call)
        recheck = f"recheck check-ready: run its job {JOB} again"
        expected = f"{LINE.format('RECHECK_READY', 'RERUN_JOB')}: PR #1375: {recheck}\n"
        assert_that((code, out), equal_to((0, expected)))
