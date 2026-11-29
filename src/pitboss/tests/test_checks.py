"""Checks: the newest run of each name, and the commit statuses beside them."""

import json
from collections.abc import Mapping
import unittest

from hamcrest import assert_that, equal_to, instance_of

from pitboss import states as s

from . import world


def statuses(*each: tuple[str, str]) -> str:
    """Commit statuses as the slurped combined status.

    Args:
        *each: context and state, the newest last.

    Returns:
        The slurped text.
    """
    rows = [{"id": i, "context": c, "state": v} for i, (c, v) in enumerate(each, 1)]
    return json.dumps([{"statuses": rows}])  # noqa: SLD801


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


def slurp(*each: Mapping[str, object]) -> str:
    """Slurp check runs.

    Args:
        *each: the runs.

    Returns:
        The text.
    """
    return json.dumps([{"check_runs": list(each)}])


class TestNewest(unittest.TestCase):
    """Newest."""

    def test_cancelled_then_passed_is_green(self) -> None:
        """A cancelled run that a later run replaced does not count."""
        found = world.state(run=CANCELLED_THEN_PASSED)
        assert_that(found, instance_of(s.Mergeable))  # noqa: SLD801

    def test_passed_then_failed_is_red(self) -> None:
        """The newest run decides, whatever it says."""
        found = world.state(
            run=(("lint", "completed", "success"), ("lint", "completed", "failure"))
        )
        assert_that(found, instance_of(s.CheckRed))  # noqa: SLD801
        assert_that(getattr(found, "failed"), equal_to(["lint"]))

    def test_older_listed_last_does_not_win(self) -> None:
        """Order in the answer does not matter, the id does."""
        found = world.state(
            checks=slurp(finished(9, "success"), finished(2, "failure"))
        )
        assert_that(found, instance_of(s.Mergeable))  # noqa: SLD801


class TestStatuses(unittest.TestCase):
    """Statuses."""

    def test_green_status(self) -> None:
        """A successful status is green."""
        found = world.state(statuses=statuses(("ci", "success")))  # noqa: SLD801
        assert_that(found, instance_of(s.Mergeable))  # noqa: SLD801

    def test_failed_status_is_red(self) -> None:
        """A failed status is red."""
        found = world.state(statuses=statuses(("ci", "failure")))  # noqa: SLD801
        assert_that(found, instance_of(s.CheckRed))  # noqa: SLD801

    def test_pending_status_waits(self) -> None:
        """A pending status is not done."""
        found = world.state(statuses=statuses(("ci", "pending")))  # noqa: SLD801
        assert_that(found, instance_of(s.ChecksPending))  # noqa: SLD801

    def test_unknown_status_is_unparseable(self) -> None:
        """A state of no known kind is unparseable."""
        found = world.state(statuses=statuses(("ci", "odd")))  # noqa: SLD801
        assert_that(  # noqa: SLD801
            world.why(found), equal_to((s.Source.STATUSES, "state"))
        )  # noqa: SLD801
