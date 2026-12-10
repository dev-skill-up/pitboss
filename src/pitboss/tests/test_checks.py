"""Checks: the newest run of each name, and the commit statuses beside them."""

from collections.abc import Mapping
import unittest

from pitboss.kinds import Tag
from pitboss import kinds

from . import patterns as pat
from .patterns import (
    typed,
    same,
    slurp_rows,
    slurp_statuses,
    state_is,
    status_row,
    why_is,
)

CANCELLED_THEN_PASSED = (
    ("lint", "completed", "cancelled"),
    ("lint", "completed", "success"),
)


def finished(number: int, conclusion: str) -> Mapping[str, object]:
    """Make a completed check run named ``a``.

    Args:
        number: its id.
        conclusion: how it ended.

    Returns:
        The run.
    """
    run = {"id": number, "name": "a", "status": "completed"}
    return run | {"conclusion": conclusion, "check_suite": {"id": 1}}


class TestNewest(unittest.TestCase):
    """Newest."""

    def test_cancelled_then_passed_is_green(self) -> None:
        """A cancelled run that a later run replaced does not count."""
        state_is(Tag.MERGEABLE, run=CANCELLED_THEN_PASSED)

    def test_passed_then_failed_is_red(self) -> None:
        """The newest run decides, whatever it says."""
        found = pat.state(
            run=(("lint", "completed", "success"), ("lint", "completed", "failure"))
        )
        typed(found, Tag.CHECK_RED)
        same(getattr(found, "failed"), ["lint"])

    def test_older_listed_last_does_not_win(self) -> None:
        """Order in the answer does not matter, the id does."""
        state_is(
            Tag.MERGEABLE,
            checks=slurp_rows(
                "check_runs", finished(9, "success"), finished(2, "failure")
            ),
        )


def listed(
    where: tuple[int, int], name: str, said: tuple[str, str | None], times: str
) -> Mapping[str, object]:
    """Make a check run as the check-runs answer of a head lists it.

    Args:
        where: its id, and the check suite of its workflow run.
        name: its name.
        said: its status and conclusion.
        times: when it started and, after a space, when it completed, if it did.

    Returns:
        The run.
    """
    number, suite = where
    status, conclusion = said
    started, _, completed = times.partition(" ")
    return {
        "id": number,
        "name": name,
        "status": status,
        "conclusion": conclusion,
        "check_suite": {"id": suite},
        "started_at": started,
        "completed_at": completed or None,
    }


CANCELLED = ("completed", "cancelled")
FAILED = ("completed", "failure")
PASSED = ("completed", "success")
SKIPPED = ("completed", "skipped")
RUNNING = ("in_progress", None)

# bats-lang/bats#674 at 1c2ef393: run 46633162309 of text-lint was cancelled,
# run 46633176232 of it passed (keyword: superseded-runs).
LINT_RERUN = (
    listed(
        (142592768847, 126122337345),
        "setup-action",
        SKIPPED,
        "2026-12-01T11:06:21Z 2026-12-01T11:06:13Z",
    ),
    listed(
        (142592753188, 126122378581),
        "text-lint / lint",
        PASSED,
        "2026-12-01T11:06:29Z 2026-12-01T11:07:25Z",
    ),
    listed(
        (142592703816, 126122339617),
        "text-lint / lint",
        CANCELLED,
        "2026-12-01T11:06:16Z 2026-12-01T11:06:27Z",
    ),
    listed(
        (142592699407, 126122337345),
        "fixtures (shard ${{ matrix.shard }})",
        SKIPPED,
        "2026-12-01T11:06:14Z 2026-12-01T11:06:13Z",
    ),
    listed(
        (142592699382, 126122337345),
        "build",
        SKIPPED,
        "2026-12-01T11:06:14Z 2026-12-01T11:06:13Z",
    ),
    listed(
        (142592699239, 126122337345),
        "check",
        SKIPPED,
        "2026-12-01T11:06:14Z 2026-12-01T11:06:13Z",
    ),
    listed(
        (142592699090, 126122337345),
        "plan",
        SKIPPED,
        "2026-12-01T11:06:14Z 2026-12-01T11:06:13Z",
    ),
    listed(
        (142592697811, 126122337345),
        "affected",
        SKIPPED,
        "2026-12-01T11:06:14Z 2026-12-01T11:06:13Z",
    ),
    listed(
        (142592695644, 126122337650),
        "canonical-files / canonical-files",
        PASSED,
        "2026-12-01T11:06:15Z 2026-12-01T11:07:47Z",
    ),
)

# bats-lang/bats#724 at 47948a16, while run 47682060320 (suite 128922484177) of
# check had its plan and build in progress beside the failed and cancelled jobs
# of the run it replaced, 47681491125 (suite 128920971471).
CHECK_RERUN = (
    listed((146185925528, 128922484177), "plan", RUNNING, "2026-12-06T18:00:48Z"),
    listed(
        (146185925513, 128922484177),
        "setup-action",
        PASSED,
        "2026-12-06T17:58:28Z 2026-12-06T17:59:38Z",
    ),
    listed((146185925502, 128922484177), "build", RUNNING, "2026-12-06T17:58:25Z"),
    listed(
        (146185151087, 128922484904),
        "canonical-files / canonical-files",
        PASSED,
        "2026-12-06T17:55:50Z 2026-12-06T17:57:11Z",
    ),
    listed(
        (146185149771, 128922484177),
        "affected",
        PASSED,
        "2026-12-06T17:57:45Z 2026-12-06T17:58:05Z",
    ),
    listed(
        (146183595271, 128920971471),
        "fixtures (shard ${{ matrix.shard }})",
        CANCELLED,
        "2026-12-06T17:50:43Z 2026-12-06T17:50:43Z",
    ),
    listed(
        (146183593486, 128920971471),
        "check",
        FAILED,
        "2026-12-06T17:50:59Z 2026-12-06T17:51:04Z",
    ),
    listed(
        (146183590394, 128920971471),
        "build",
        CANCELLED,
        "2026-12-06T17:50:43Z 2026-12-06T17:50:43Z",
    ),
    listed(
        (146183590388, 128920971471),
        "setup-action",
        PASSED,
        "2026-12-06T17:50:59Z 2026-12-06T17:52:12Z",
    ),
    listed(
        (146183590362, 128920971471),
        "plan",
        CANCELLED,
        "2026-12-06T17:50:43Z 2026-12-06T17:50:43Z",
    ),
    listed(
        (146183347392, 128920972005),
        "canonical-files / canonical-files",
        CANCELLED,
        "2026-12-06T17:50:34Z 2026-12-06T17:50:57Z",
    ),
    listed(
        (146183347111, 128920971471),
        "affected",
        PASSED,
        "2026-12-06T17:50:29Z 2026-12-06T17:50:42Z",
    ),
)


class TestReplacedRuns(unittest.TestCase):
    """A workflow run that a newer run of the same workflow replaced says nothing."""

    def test_a_cancelled_run_then_a_passed_run_is_green(self) -> None:
        """bats#674: the passed run of text-lint decides, not the cancelled one."""
        state_is(Tag.MERGEABLE, checks=slurp_rows("check_runs", *LINT_RERUN))

    def test_the_lint_s_own_status_still_fails(self) -> None:
        """bats#674's text-lint status, which refused the body, is not green (#681)."""
        refused = status_row(
            "text-lint",
            "failure",
            60311770956,
            description="PR body: the first line is Fixes #N for the ticket",
            updated_at="2026-12-01T11:07:22Z",
        )
        found = pat.state(
            checks=slurp_rows("check_runs", *LINT_RERUN),
            statuses=slurp_statuses(refused),
        )
        typed(found, Tag.BODY_REFUSED)
        same(getattr(found, "pending"), ["text-lint"])

    def test_a_replaced_run_beside_a_running_one_is_pending(self) -> None:
        """bats#724: the newer run is running, and its check is not there yet."""
        state_is(Tag.CHECKS_PENDING, checks=slurp_rows("check_runs", *CHECK_RERUN))

    def test_the_newer_run_is_newer_whatever_its_ids(self) -> None:
        """The suite decides, not the id of a row: a late row of an old run loses."""
        late = listed(
            (9, 1), "lint", CANCELLED, "2026-12-01T11:06:16Z 2026-12-01T11:06:27Z"
        )
        passed = listed(
            (5, 2), "lint", PASSED, "2026-12-01T11:06:29Z 2026-12-01T11:07:25Z"
        )
        state_is(Tag.MERGEABLE, checks=slurp_rows("check_runs", late, passed))

    def test_another_workflow_s_failure_still_fails(self) -> None:
        """A suite that shares no check with a newer one is not replaced."""
        failed = listed(
            (3, 1), "check", FAILED, "2026-12-06T17:50:59Z 2026-12-06T17:51:04Z"
        )
        passed = listed(
            (4, 2), "lint", PASSED, "2026-12-06T17:51:00Z 2026-12-06T17:52:00Z"
        )
        found = pat.state(checks=slurp_rows("check_runs", failed, passed))
        typed(found, Tag.CHECK_RED)
        same(getattr(found, "failed"), ["check"])


class TestStatuses(unittest.TestCase):
    """Statuses."""

    def test_green_status(self) -> None:
        """A successful status is green."""
        state_is(Tag.MERGEABLE, statuses=slurp_statuses(status_row("ci", "success")))

    def test_failed_status_is_red(self) -> None:
        """A failed status is red."""
        state_is(Tag.CHECK_RED, statuses=slurp_statuses(status_row("ci", "failure")))

    def test_pending_status_waits(self) -> None:
        """A pending status is not done."""
        state_is(
            Tag.CHECKS_PENDING, statuses=slurp_statuses(status_row("ci", "pending"))
        )

    def test_unknown_status_is_unparseable(self) -> None:
        """A state of no known kind is unparseable."""
        found = pat.state(statuses=slurp_statuses(status_row("ci", "odd")))
        why_is(found, kinds.Source.STATUSES, "state")
