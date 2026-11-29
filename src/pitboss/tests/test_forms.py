"""The forms the old tooling wrote, read as the states they are."""

import unittest

from hamcrest import assert_that, equal_to, instance_of

from pitboss import digests
from pitboss import states as s

from . import world

OLD_REVIEW = f"Verdict: changes needed. Reviewed head {world.HEAD}."
OLD_PLAN_CHECK = "Plan check\nPlan check: refused, Done-when edit findings: 1"


BODY_NOW = digests.text_digest(world.BODY)


def ruling_at(head: str, body: str) -> str:
    """Write a ruling that names a head and a body.

    Args:
        head: the head it names.
        body: the body digest it names.

    Returns:
        The comment.
    """
    return f"Opus ruling at head {head}.\nRuling: do these steps\nBody: {body}\n\ngo"


class TestOldForms(unittest.TestCase):
    """Old forms."""

    def test_qualified_grade(self) -> None:  # noqa: SLD801
        """A grade with a note after it is the grade."""
        found = world.state(  # noqa: SLD801
            thread=[  # noqa: SLD801
                world.PLAN_OK,
                world.review(plan="approved (fixed)"),
            ]  # noqa: SLD801
        )
        assert_that(found, instance_of(s.Mergeable))  # noqa: SLD801

    def test_plan_check_refused_with_reasons(self) -> None:
        """A plan check that refuses with reasons is a refusal."""
        found = world.state(thread=[OLD_PLAN_CHECK])
        assert_that(found, instance_of(s.PlanRefused))

    def test_old_verdict_review(self) -> None:
        """A review that is only a verdict of a head is a review of it."""
        found = world.state(thread=[world.PLAN_OK, OLD_REVIEW])
        assert_that(found, instance_of(s.Rejected))

    def test_unknown_grade_with_note_still_unparseable(self) -> None:  # noqa: SLD801
        """A qualifier does not make an unknown grade known."""
        found = world.state(thread=[world.review(plan="maybe (fixed)")])
        assert_that(  # noqa: SLD801
            world.why(found), equal_to((s.Source.COMMENTS, "Plan"))  # noqa: SLD801
        )  # noqa: SLD801

    def test_unknown_plan_check_word_with_note(self) -> None:  # noqa: SLD801
        """An unknown plan check word is still unparseable."""
        found = world.state(  # noqa: SLD801
            thread=["Plan check\nPlan check: later, maybe"]
        )  # noqa: SLD801
        assert_that(  # noqa: SLD801
            world.why(found),
            equal_to((s.Source.COMMENTS, "Plan check")),  # noqa: SLD801
        )  # noqa: SLD801

    def test_ruling_with_steps_line(self) -> None:
        """A ruling that only has a Steps line gives steps."""
        found = world.state(  # noqa: SLD801
            thread=["Opus ruling at head x.\nSteps: 1. do it"]
        )  # noqa: SLD801
        assert_that(found, instance_of(s.RulingSteps))  # noqa: SLD801
        assert_that(getattr(found, "steps"), equal_to("1. do it"))

    def test_ruling_without_either_line(self) -> None:  # noqa: SLD801
        """A ruling with neither line is unparseable."""
        found = world.state(thread=["Opus ruling at head x."])  # noqa: SLD801
        assert_that(  # noqa: SLD801
            world.why(found), equal_to((s.Source.COMMENTS, "Ruling"))  # noqa: SLD801
        )  # noqa: SLD801

    def test_steps_pending_while_pr_is_as_ruled(self) -> None:
        """The steps are pending while the head and the body are the ruling's."""
        found = world.state(thread=[ruling_at(world.HEAD, BODY_NOW)])
        assert_that(found, instance_of(s.RulingSteps))  # noqa: SLD801

    def test_body_change_finishes_the_steps(self) -> None:
        """A body that is not the ruling's means the steps were done."""
        found = world.state(thread=[ruling_at(world.HEAD, "0" * 16)])
        assert_that(found, instance_of(s.Unreviewed))  # noqa: SLD801

    def test_head_change_finishes_the_steps(self) -> None:
        """A head that is not the ruling's means the steps were done."""
        found = world.state(thread=[ruling_at("b" * 40, BODY_NOW)])
        assert_that(found, instance_of(s.Unreviewed))  # noqa: SLD801
