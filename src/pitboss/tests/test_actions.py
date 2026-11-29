"""Actions write what their state carries; reviews and plan checks are composed."""

import dataclasses
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, contains_string, equal_to

from pitboss import actions, briefs, parse
from pitboss import states as s
from pitboss.states import Action as Verb

from . import world

PR = s.Handle(number=3, head="h" * 40, branch="br", node="NODE", fixes=())
REF = s.Ref(repo="o/r", number=7)
SUBJECT = s.Subject(body_digest="b1", plan_digest="p1", tickets=[(REF, "t1")])


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Spy:
    """The edge that records each write it is given.

    Attributes:
        recorded: the writes, in order.
    """

    recorded: list[actions.Write] = dataclasses.field(  # noqa: SLD803
        default_factory=list
    )

    def write(self, w: actions.Write) -> None:  # noqa: SLD303
        """Record a write.

        Args:
            w: the write.
        """
        self.recorded.append(w)


def ran(
    do: Verb, state: s.State, ask: actions.Ask = actions.Ask()
) -> tuple[actions.Outcome, Sequence[actions.Write]]:
    """Run an action against a spy.

    Args:
        do: the action.
        state: the state.
        ask: what the caller gives.

    Returns:
        The outcome and the writes.
    """
    spy = Spy()
    return actions.run(do, state, ask, spy), spy.recorded


class TestActions(unittest.TestCase):
    """Actions."""

    def test_merge(self) -> None:
        """Merge."""
        out, wrote = ran(Verb.MERGE, s.Mergeable(pr=PR))
        assert_that(out, equal_to(actions.Done(do=Verb.MERGE)))
        assert_that(wrote, equal_to([actions.Write(do=Verb.MERGE, number=3)]))

    def test_undraft(self) -> None:
        """Undraft."""
        _, wrote = ran(Verb.UNDRAFT, s.DraftApproved(pr=PR))
        assert_that(
            wrote, equal_to([actions.Write(do=Verb.UNDRAFT, number=3, node="NODE")])
        )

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
            wrote, equal_to([actions.Write(do=Verb.PUSH, number=3, branch="br")])
        )

    def test_ruling(self) -> None:
        """Ruling."""
        ask = actions.Ask(text="Opus ruling\nRuling: do these steps")
        _, wrote = ran(Verb.RULING, s.RejectedAgain(pr=PR, reasons=[]), ask)
        assert_that(wrote[0].text, equal_to(ask.text))

    def test_pr_create(self) -> None:
        """Pr create."""
        state = s.TicketNeedsPr(number=9, title="Title")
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
        _, wrote = ran(Verb.PLAN_CHECK, s.PlanUnchecked(pr=PR), ask)
        assert_that(wrote[0].text, equal_to("Plan check\nPlan check: refused"))

    def test_report(self) -> None:
        """Report."""
        state = s.RulingOwner(pr=PR, words="escalate")
        out, wrote = ran(Verb.REPORT, state)
        assert_that(out, equal_to(actions.Reported(brief=briefs.brief(state))))
        assert_that(wrote, equal_to([]))

    def test_file_ticket(self) -> None:
        """File ticket."""
        spy = Spy()
        out = actions.file_ticket(actions.Ask(text="T"), spy)
        assert_that(out, equal_to(actions.Done(do=Verb.FILE_TICKET)))
        assert_that(spy.recorded[0].text, equal_to("T"))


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
        text = self.text(actions.Ask(text="why"))
        assert_that(text, contains_string("of head " + "h" * 40 + ": approved"))
        assert_that(text, contains_string("Plan: approved"))
        assert_that("Verdict:" in text, equal_to(False))
        assert_that(text, contains_string("Ticket: o/r#7 t1"))
        assert_that(text, contains_string("Plan-digest: p1"))
        assert_that(text, contains_string("Body: b1"))
        assert_that(text.endswith("\n\nwhy"), equal_to(True))

    def test_both_graded(self) -> None:
        """Both graded."""
        ask = actions.Ask(execution=[s.Grade.CHANGES_NEEDED])
        text = self.text(ask)
        assert_that(text, contains_string(": changes needed"))
        assert_that(text, contains_string("Execution: changes needed"))
        assert_that(text, contains_string("Verdict: changes needed"))

    def test_composed_review_is_read_back(self) -> None:
        """Composed review is read back."""
        state = parse.pull(world.texts(thread=[world.PLAN_OK]), "o/r", 3)
        assert isinstance(state, s.Unreviewed)
        ask = actions.Ask(execution=[s.Grade.APPROVED], text="ok")
        spy = Spy()
        actions.run(Verb.REVIEW, state, ask, spy)
        again = parse.pull(
            world.texts(thread=[world.PLAN_OK, spy.recorded[0].text]), "o/r", 3
        )
        assert_that(again, equal_to(s.Mergeable(pr=state.pr)))
