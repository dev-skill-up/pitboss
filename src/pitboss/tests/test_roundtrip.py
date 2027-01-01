"""What an action writes is what the parser reads."""

import unittest

from pitboss.trust import Commented
from pitboss import actions, composed, waiting
from pitboss import states as s
from pitboss import handles
from pitboss import asks, kinds
from pitboss.kinds import Action as Verb, Tag

from . import world
from .doubles import checked
from . import patterns as pat
from .said import passing, steps_ruling


def subject() -> s.Subject:
    """Read what a review records of the world's PR.

    Returns:
        The subject.
    """
    found = pat.planned()
    found = pat.narrowed(found, s.Subjected, Tag.UNREVIEWED)
    return found.subject


def ruling(
    ask: actions.Ask = steps_ruling("go"),
) -> str:
    """Write a ruling on a PR that was rejected again.

    Args:
        ask: what the owner says.

    Returns:
        The comment.
    """
    again = s.RejectedAgain(pr=pat.world_pr(), reasons=[], subject=subject())
    return pat.written(Verb.RULING, again, ask)


def steps_done(first: str) -> str:
    """Say the steps of a ruling done and assert that the PR is planned again.

    Args:
        first: the ruling comment.

    Returns:
        The comment that says it.
    """
    found = pat.state(thread=[first])
    assert isinstance(found, s.RulingSteps)
    pat.next_is(found, Verb.STEPS_DONE)
    done = pat.written(Verb.STEPS_DONE, found)
    pat.state_is(Tag.PLAN_UNCHECKED, thread=[first, done])
    return done


def plan_check(ask: actions.Ask) -> str:
    """Write the plan check of a PR with no comments.

    Args:
        ask: what the checker says.

    Returns:
        The comment.
    """
    return pat.written(Verb.PLAN_CHECK, pat.state(thread=[]), ask)


def reviewed(kind: Tag, grade: kinds.Grade) -> None:
    """Assert how a review of the world's PR with an Execution grade is read back.

    Args:
        kind: the state it is read as.
        grade: the Execution grade.
    """
    ask = checked(actions.Ask(text="ok", plan=kinds.Grade.APPROVED, execution=[grade]))
    text = pat.written(Verb.REVIEW, pat.planned(), ask)
    pat.state_is(kind, thread=[world.PLAN_OK, text])


class TestRoundTrip(unittest.TestCase):
    """Round trip."""

    def test_ruling_steps(self) -> None:
        """A ruling for steps is read as steps."""
        pat.state_is(Tag.RULING_STEPS, thread=[ruling()])

    def test_old_ruling_then_steps_done_is_planned_again(self) -> None:
        """A ruling that names no head or body ends when the steps are said done."""
        steps_done("Opus ruling\nRuling: do these steps\nSteps: fix it")

    def test_new_ruling_then_steps_done_is_planned_again(self) -> None:
        """The same for a ruling that names the head and the body."""
        pat.has(steps_done(ruling()), f"head {pat.world_pr().head}")

    def test_ruling_escalated(self) -> None:
        """A ruling that escalates is read as an escalation."""
        ask = actions.Ask(text="why", ruling=asks.Ruling.ESCALATE)
        pat.state_is(Tag.RULING_OWNER, thread=[ruling(ask)])

    def test_plan_check_ok(self) -> None:
        """A passed plan check is read as passed."""
        pat.state_is(
            Tag.UNREVIEWED,
            thread=[plan_check(passing("fine"))],
        )

    def test_plan_check_refused(self) -> None:
        """A refused plan check is read as refused."""
        ask = actions.Ask(text="thin", verdict=asks.Verdict.REFUSED)
        pat.state_is(Tag.PLAN_REFUSED, thread=[plan_check(ask)])

    def test_review_approved(self) -> None:
        """An approving review of the head is read as approving."""
        reviewed(Tag.MERGEABLE, kinds.Grade.APPROVED)

    def test_review_rejected(self) -> None:
        """A review that asks for changes is read as a rejection."""
        reviewed(Tag.REJECTED, kinds.Grade.CHANGES_NEEDED)


PLAN_ONLY = pat.plan_only("plan fine")
EDITED = world.review(digest="0" * 16)


def plan_reviewed(kind: Tag, ask: actions.Ask, **over: object) -> None:
    """Assert how the review of a draft's Plan is read back.

    Args:
        kind: the state it is read as.
        ask: what the reviewer says.
        **over: fields of the PR after the review, the draft kept unless replaced.
    """
    draft = pat.planned(draft=True)
    text = pat.written(Verb.REVIEW_PLAN, draft, ask)
    after = {"draft": True, "thread": [world.PLAN_OK, text], **over}
    pat.state_is(kind, **after)


class TestDraftPlanReview(unittest.TestCase):
    """A review of the Plan of a draft."""

    def test_draft_with_a_plan_only_review_goes_on_to_ready(self) -> None:
        """The grounds are not execution rejections."""
        plan_reviewed(Tag.DRAFT_APPROVED, PLAN_ONLY)

    def test_ready_with_a_plan_only_review_is_unreviewed(self) -> None:
        """Out of draft, the Execution still needs a review."""
        plan_reviewed(Tag.UNREVIEWED, PLAN_ONLY, draft=False)

    def test_a_review_that_asks_for_changes_is_rejected(self) -> None:
        """A draft whose Plan needs changes is answered, not marked ready."""
        ask = checked(pat.plan_changes("no"))
        plan_reviewed(Tag.REJECTED, ask)


class TestBlockedComment(unittest.TestCase):
    """What the block verb writes, the parser reads."""

    def test_the_comment_is_read_back(self) -> None:
        """Each item written is read as a dependency."""
        on = [handles.Ref(repo="a/b", number=329), handles.Ref(repo="o/r", number=12)]
        said = world.comments(composed.blocked_text(on))
        pat.same(waiting.wanted(world.pull(), Commented(comments=said), [], "o/r"), on)


class TestDraftPlanEdited(unittest.TestCase):
    """The Plan of a draft changed after its review."""

    def test_the_action_is_a_plan_review_then_the_draft_goes_on(self) -> None:
        """Edited Plan, REVIEW_PLAN, then undraft."""
        thread = [world.PLAN_OK, EDITED]
        edited = pat.state(draft=True, thread=thread)
        pat.moves(edited, Tag.DRAFT_PLAN_EDITED, Verb.REVIEW_PLAN)
        text = pat.written(Verb.REVIEW_PLAN, edited, PLAN_ONLY)
        pat.state_is(Tag.DRAFT_APPROVED, draft=True, thread=[*thread, text])

    def test_with_e2e_files_it_dispatches(self) -> None:
        """The same review of a draft that changes e2e files needs the e2e run."""
        thread = [world.PLAN_OK, EDITED]
        files = ["e2e/a.spec"]
        edited = pat.state(draft=True, thread=thread, changed=files)
        text = pat.written(Verb.REVIEW_PLAN, edited, PLAN_ONLY)
        after = [*thread, text]
        pat.state_is(Tag.DRAFT_NEEDS_E2E, draft=True, thread=after, changed=files)

    def test_a_ready_pr_is_still_plan_edited(self) -> None:
        """Out of draft the review grades the Execution too."""
        pat.state_is(Tag.PLAN_EDITED, thread=[world.PLAN_OK, EDITED])
