"""What an action writes is what the parser reads."""

import unittest

from hamcrest import assert_that, contains_string, equal_to, instance_of

from pitboss import actions, composed, machine, waiting
from pitboss import states as s
from pitboss.states import Action as Verb

from . import world
from .doubles import checked, ran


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

    def test_old_ruling_then_steps_done_is_planned_again(self) -> None:
        """A ruling that names no head or body ends when the steps are said done."""
        old = "Opus ruling\nRuling: do these steps\nSteps: fix it"
        found = world.state(thread=[old])
        assert isinstance(found, s.RulingSteps)
        assert_that(machine.next_rule(found).do, equal_to(Verb.STEPS_DONE))
        done = written(Verb.STEPS_DONE, found, actions.Ask())
        assert_that(world.state(thread=[old, done]), instance_of(s.PlanUnchecked))

    def test_new_ruling_then_steps_done_is_planned_again(self) -> None:
        """The same for a ruling that names the head and the body."""
        pr = world.state().pr  # type: ignore[union-attr]
        rejected = s.RejectedAgain(pr=pr, reasons=[], subject=subject())  # noqa: SLD801
        text = written(Verb.RULING, rejected, actions.Ask(text="go"))
        found = world.state(thread=[text])
        assert isinstance(found, s.RulingSteps)
        done = written(Verb.STEPS_DONE, found, actions.Ask())
        assert_that(done, contains_string(f"head {pr.head}"))
        assert_that(world.state(thread=[text, done]), instance_of(s.PlanUnchecked))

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
        ask = checked(actions.Ask(text="ok", execution=[s.Grade.APPROVED]))
        text = written(  # noqa: SLD801
            Verb.REVIEW, world.state(thread=[world.PLAN_OK]), ask  # noqa: SLD801
        )  # noqa: SLD801
        assert_that(
            world.state(thread=[world.PLAN_OK, text]),  # noqa: SLD801
            instance_of(s.Mergeable),  # noqa: SLD801
        )  # noqa: SLD801

    def test_review_rejected(self) -> None:
        """A review that asks for changes is read as a rejection."""
        ask = checked(actions.Ask(text="no", execution=[s.Grade.CHANGES_NEEDED]))
        text = written(  # noqa: SLD801
            Verb.REVIEW, world.state(thread=[world.PLAN_OK]), ask  # noqa: SLD801
        )  # noqa: SLD801
        assert_that(
            world.state(thread=[world.PLAN_OK, text]),  # noqa: SLD801
            instance_of(s.Rejected),  # noqa: SLD801
        )  # noqa: SLD801


PLAN_ONLY = checked(actions.Ask(text="plan fine"))
EDITED = world.review(digest="0" * 16)


class TestDraftPlanReview(unittest.TestCase):
    """A review of the Plan of a draft."""

    def test_draft_with_a_plan_only_review_goes_on_to_ready(self) -> None:
        """The grounds are not execution rejections."""
        draft = world.state(draft=True, thread=[world.PLAN_OK])  # noqa: SLD801
        text = written(Verb.REVIEW_PLAN, draft, PLAN_ONLY)  # noqa: SLD801
        found = world.state(draft=True, thread=[world.PLAN_OK, text])
        assert_that(found, instance_of(s.DraftApproved))  # noqa: SLD801

    def test_ready_with_a_plan_only_review_is_unreviewed(self) -> None:
        """Out of draft, the Execution still needs a review."""
        draft = world.state(draft=True, thread=[world.PLAN_OK])  # noqa: SLD801
        text = written(Verb.REVIEW_PLAN, draft, PLAN_ONLY)  # noqa: SLD801
        found = world.state(thread=[world.PLAN_OK, text])  # noqa: SLD801
        assert_that(found, instance_of(s.Unreviewed))

    def test_a_review_that_asks_for_changes_is_rejected(self) -> None:
        """A draft whose Plan needs changes is answered, not marked ready."""
        draft = world.state(draft=True, thread=[world.PLAN_OK])  # noqa: SLD801
        ask = checked(
            actions.Ask(text="no", plan=s.Grade.CHANGES_NEEDED)  # noqa: SLD801
        )  # noqa: SLD801
        text = written(Verb.REVIEW_PLAN, draft, ask)
        found = world.state(draft=True, thread=[world.PLAN_OK, text])
        assert_that(found, instance_of(s.Rejected))


class TestBlockedComment(unittest.TestCase):
    """What the block verb writes, the parser reads."""

    def test_the_comment_is_read_back(self) -> None:
        """Each item written is read as a dependency."""
        on = [s.Ref(repo="a/b", number=329), s.Ref(repo="o/r", number=12)]
        said = world.comments(composed.blocked_text(on))
        assert_that(waiting.wanted(world.pull(), said, [], "o/r"), equal_to(on))


class TestDraftPlanEdited(unittest.TestCase):
    """The Plan of a draft changed after its review."""

    def test_the_action_is_a_plan_review_then_the_draft_goes_on(self) -> None:
        """Edited Plan, REVIEW_PLAN, then undraft."""
        thread = [world.PLAN_OK, EDITED]  # noqa: SLD801
        edited = world.state(draft=True, thread=thread)
        assert_that(edited, instance_of(s.DraftPlanEdited))
        assert_that(machine.next_rule(edited).do, equal_to(Verb.REVIEW_PLAN))
        text = written(Verb.REVIEW_PLAN, edited, PLAN_ONLY)  # noqa: SLD801
        found = world.state(draft=True, thread=[*thread, text])
        assert_that(found, instance_of(s.DraftApproved))

    def test_with_e2e_files_it_dispatches(self) -> None:
        """The same review of a draft that changes e2e files needs the e2e run."""
        thread = [world.PLAN_OK, EDITED]  # noqa: SLD801
        edited = world.state(draft=True, thread=thread, changed=["e2e/a.spec"])
        text = written(Verb.REVIEW_PLAN, edited, PLAN_ONLY)  # noqa: SLD801
        found = world.state(draft=True, thread=[*thread, text], changed=["e2e/a.spec"])
        assert_that(found, instance_of(s.DraftNeedsE2E))

    def test_a_ready_pr_is_still_plan_edited(self) -> None:
        """Out of draft the review grades the Execution too."""
        found = world.state(thread=[world.PLAN_OK, EDITED])
        assert_that(found, instance_of(s.PlanEdited))
