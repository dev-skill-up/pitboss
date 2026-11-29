"""What an action writes is what the parser reads."""

import unittest

from hamcrest import assert_that, instance_of

from pitboss import actions
from pitboss import states as s
from pitboss.states import Action as Verb

from . import world
from .doubles import ran


def written(do: Verb, state: s.State, ask: actions.Ask) -> str:
    """Run an action and take the one comment it wrote.

    Args:
        do: the action.
        state: the state it is run on.
        ask: what the caller gives.

    Returns:
        The text of the comment.
    """
    _, wrote = ran(do, state, ask)
    return wrote[0].text


def subject() -> s.Subject:
    """Read what a review records of the world's PR.

    Returns:
        The subject.
    """
    found = world.state(thread=[world.PLAN_OK])  # noqa: SLD801
    assert isinstance(found, s.Unreviewed)
    return found.subject


class TestRoundTrip(unittest.TestCase):
    """Round trip."""

    def test_ruling_steps(self) -> None:
        """A ruling for steps is read as steps."""
        pr = world.state().pr  # type: ignore[union-attr]
        text = written(
            Verb.RULING,
            s.RejectedAgain(pr=pr, reasons=[], subject=subject()),  # noqa: SLD801
            actions.Ask(text="go"),
        )
        assert_that(world.state(thread=[text]), instance_of(s.RulingSteps))

    def test_ruling_escalated(self) -> None:
        """A ruling that escalates is read as an escalation."""
        pr = world.state().pr  # type: ignore[union-attr]
        ask = actions.Ask(text="why", ruling=s.Ruling.ESCALATE)
        text = written(
            Verb.RULING,
            s.RejectedAgain(pr=pr, reasons=[], subject=subject()),  # noqa: SLD801
            ask,  # noqa: SLD801
        )
        assert_that(world.state(thread=[text]), instance_of(s.RulingOwner))

    def test_plan_check_ok(self) -> None:
        """A passed plan check is read as passed."""
        text = written(
            Verb.PLAN_CHECK, world.state(thread=[]), actions.Ask(text="fine")
        )
        assert_that(world.state(thread=[text]), instance_of(s.Unreviewed))

    def test_plan_check_refused(self) -> None:
        """A refused plan check is read as refused."""
        ask = actions.Ask(text="thin", verdict=s.Verdict.REFUSED)
        text = written(Verb.PLAN_CHECK, world.state(thread=[]), ask)
        assert_that(world.state(thread=[text]), instance_of(s.PlanRefused))

    def test_review_approved(self) -> None:
        """An approving review of the head is read as approving."""
        ask = actions.Ask(text="ok", execution=[s.Grade.APPROVED])
        text = written(  # noqa: SLD801
            Verb.REVIEW, world.state(thread=[world.PLAN_OK]), ask  # noqa: SLD801
        )  # noqa: SLD801
        assert_that(
            world.state(thread=[world.PLAN_OK, text]),  # noqa: SLD801
            instance_of(s.Mergeable),  # noqa: SLD801
        )  # noqa: SLD801

    def test_review_rejected(self) -> None:
        """A review that asks for changes is read as a rejection."""
        ask = actions.Ask(text="no", execution=[s.Grade.CHANGES_NEEDED])
        text = written(  # noqa: SLD801
            Verb.REVIEW, world.state(thread=[world.PLAN_OK]), ask  # noqa: SLD801
        )  # noqa: SLD801
        assert_that(
            world.state(thread=[world.PLAN_OK, text]),  # noqa: SLD801
            instance_of(s.Rejected),  # noqa: SLD801
        )  # noqa: SLD801
