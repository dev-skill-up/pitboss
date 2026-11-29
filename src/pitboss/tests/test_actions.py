"""Actions write what their state carries; reviews and plan checks are composed."""

import unittest

from hamcrest import assert_that, contains_string, equal_to, instance_of

from pitboss import actions, briefs, filing, parse
from pitboss import states as s
from pitboss.states import Action as Verb

from . import world
from .doubles import PR, REF, SUBJECT, Spy, checked, mergeable, ran  # noqa: F401


class TestActions(unittest.TestCase):
    """Actions."""

    def test_merge(self) -> None:
        """Merge."""
        out, wrote = ran(Verb.MERGE, mergeable(PR))
        assert_that(out, equal_to(actions.Done(do=Verb.MERGE)))
        assert_that(wrote, equal_to([actions.Write(do=Verb.MERGE, number=3)]))

    def test_undraft(self) -> None:
        """Undraft."""
        _, wrote = ran(Verb.UNDRAFT, s.DraftApproved(pr=PR))
        assert_that(wrote, equal_to([actions.Write(do=Verb.UNDRAFT, number=3)]))

    def test_update_branch(self) -> None:
        """Update branch."""
        _, wrote = ran(Verb.UPDATE_BRANCH, s.Conflict(pr=PR))
        assert_that(wrote, equal_to([actions.Write(do=Verb.UPDATE_BRANCH, number=3)]))

    def test_dispatch(self) -> None:
        """Dispatch."""
        _, wrote = ran(Verb.DISPATCH, s.DraftNeedsE2E(pr=PR))
        assert_that(wrote, equal_to([actions.Write(do=Verb.DISPATCH, branch="br")]))

    def test_push(self) -> None:
        """Push."""
        _, wrote = ran(Verb.PUSH, s.Rejected(pr=PR, reasons=[]))
        assert_that(
            wrote,
            equal_to(
                [actions.Write(do=Verb.PUSH, number=3, branch="br", head=PR.head)]
            ),
        )

    def test_ruling(self) -> None:
        """Ruling."""
        ask = actions.Ask(text="go")
        _, wrote = ran(
            Verb.RULING, s.RejectedAgain(pr=PR, reasons=[], subject=SUBJECT), ask
        )
        assert_that(
            wrote[0].text,
            equal_to(
                f"Opus ruling at head {PR.head}.\n"
                "Ruling: do these steps\nBody: b1\n\ngo"
            ),
        )

    def test_pr_create(self) -> None:
        """Pr create."""
        state = s.TicketNeedsPr(number=9, form=world.form("Title"))
        _, wrote = ran(Verb.PR_CREATE, state, actions.Ask(branch="work"))
        assert_that(
            wrote,
            equal_to(
                [
                    actions.Write(
                        do=Verb.PR_CREATE, number=9, text="Title", branch="work"
                    )
                ]
            ),
        )

    def test_plan_check(self) -> None:
        """Plan check."""
        ask = actions.Ask(verdict=s.Verdict.REFUSED)
        _, wrote = ran(Verb.PLAN_CHECK, s.PlanUnchecked(pr=PR, subject=SUBJECT), ask)
        assert_that(
            wrote[0].text, equal_to("Plan check\nPlan check: refused\nPlan-digest: p1")
        )

    def test_report(self) -> None:
        """Report."""
        state = s.RulingOwner(pr=PR, words="escalate")
        out, wrote = ran(Verb.REPORT, state)
        assert_that(out, equal_to(actions.Reported(brief=briefs.brief(state))))
        assert_that(wrote, equal_to([]))

    def test_file_ticket(self) -> None:
        """File ticket."""
        spy = Spy()
        out = filing.file_ticket(world.form("T"), spy)
        assert_that(out, equal_to(actions.Done(do=Verb.FILE_TICKET)))
        wrote = spy.recorded[0]
        assert_that((wrote.text, wrote.label), equal_to(("T", "p1")))
        assert_that(wrote.body, contains_string("(evidence: `bats check`)"))


class TestReview(unittest.TestCase):
    """Review."""

    def text(self, ask: actions.Ask) -> str:  # noqa: SLD303
        """Write a review of an unreviewed PR.

        Args:
            ask: what the caller gives.

        Returns:
            The text of the comment.
        """
        _, wrote = ran(Verb.REVIEW, s.Unreviewed(pr=PR, subject=SUBJECT), ask)
        return wrote[0].text

    def test_approved_plan_only(self) -> None:
        """Approved plan only."""
        _, wrote = ran(
            Verb.REVIEW_PLAN,
            s.DraftUnreviewed(pr=PR, subject=SUBJECT),
            checked(actions.Ask(text="why")),
        )
        text = wrote[0].text
        assert_that(text, contains_string("of head " + "h" * 40 + ": approved"))
        assert_that(text, contains_string("Plan: approved"))
        assert_that("Verdict:" in text, equal_to(False))
        assert_that(text, contains_string("Ticket: o/r#7 t1"))
        assert_that(text, contains_string("Plan-digest: p1"))
        assert_that(text, contains_string("Body: b1"))
        assert_that(text.endswith("\n\nwhy"), equal_to(True))

    def test_both_graded(self) -> None:
        """Both graded."""
        ask = checked(actions.Ask(execution=[s.Grade.CHANGES_NEEDED]))
        text = self.text(ask)
        assert_that(text, contains_string(": changes needed"))
        assert_that(text, contains_string("Execution: changes needed"))
        assert_that(text, contains_string("Verdict: changes needed"))

    def test_composed_review_is_read_back(self) -> None:
        """Composed review is read back."""
        state = parse.pull(world.texts(thread=[world.PLAN_OK]), "o/r", 3)
        assert isinstance(state, s.Unreviewed)
        ask = checked(actions.Ask(execution=[s.Grade.APPROVED], text="ok"))
        spy = Spy()
        actions.run(Verb.REVIEW, state, ask, spy)
        again = parse.pull(
            world.texts(thread=[world.PLAN_OK, spy.recorded[0].text]), "o/r", 3
        )
        assert_that(again, equal_to(mergeable(state.pr)))


class TestRefusals(unittest.TestCase):
    """What a verb takes and needs."""

    def test_a_review_needs_the_execution(self) -> None:
        """A review of a ready PR with no Execution grade writes nothing."""
        out, wrote = ran(
            Verb.REVIEW,
            s.Unreviewed(pr=PR, subject=SUBJECT),
            checked(actions.Ask(text="x")),
        )
        assert_that(
            out, equal_to(actions.Refused(do=Verb.REVIEW, why="REVIEW needs execution"))
        )
        assert_that(wrote, equal_to([]))

    def test_a_plan_review_takes_no_execution(self) -> None:
        """The review of a draft grades no Execution."""
        ask = checked(actions.Ask(execution=(s.Grade.APPROVED,)))  # noqa: SLD801
        out, wrote = ran(
            Verb.REVIEW_PLAN, s.DraftUnreviewed(pr=PR, subject=SUBJECT), ask
        )
        assert_that(out, instance_of(actions.Refused))  # noqa: SLD801
        assert_that(wrote, equal_to([]))

    def test_block_writes_the_dependency(self) -> None:
        """The comment names each item."""
        spy = Spy()
        ask = actions.Ask(on=(REF, s.Ref(repo="a/b", number=2)))
        out = actions.block(3, ask, spy)
        assert_that(out, equal_to(actions.Done(do=Verb.BLOCK)))
        assert_that(spy.recorded[0].number, equal_to(3))
        assert_that(spy.recorded[0].text, contains_string("o/r#7, a/b#2"))

    def test_block_needs_an_item(self) -> None:
        """No item, no comment."""
        spy = Spy()
        out = actions.block(3, actions.Ask(), spy)
        assert_that(out, instance_of(actions.Refused))  # noqa: SLD801
        assert_that(spy.recorded, equal_to([]))
