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
    return {"id": number, "name": "a", "status": "completed", "conclusion": conclusion}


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
