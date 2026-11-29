"""Actions write what their state carries; reviews and plan checks are composed."""

import unittest
from collections.abc import Sequence

from hamcrest import assert_that, contains_string, equal_to

from pitboss import actions, briefs, parse
from pitboss import states as s
from pitboss.states import Action as A

from . import world as w

PR = s.Handle(number=3, head="h" * 40, branch="br", node="NODE", fixes=())
REF = s.Ref(repo="o/r", number=7)
SUBJECT = s.Subject(body_digest="b1", plan_digest="p1", tickets=[(REF, "t1")])


class Spy:
    def __init__(self) -> None:
        self.writes: list[actions.Write] = []

    def write(self, w: actions.Write) -> None:
        self.writes.append(w)


def ran(
    do: A, state: s.State, ask: actions.Ask = actions.Ask()
) -> tuple[actions.Outcome, Sequence[actions.Write]]:
    spy = Spy()
    return actions.run(do, state, ask, spy), spy.writes


class TestActions(unittest.TestCase):
    def test_merge(self) -> None:
        out, wrote = ran(A.MERGE, s.Mergeable(pr=PR))
        assert_that(out, equal_to(actions.Done(do=A.MERGE)))
        assert_that(wrote, equal_to([actions.Write(do=A.MERGE, number=3)]))

    def test_undraft(self) -> None:
        _, wrote = ran(A.UNDRAFT, s.DraftApproved(pr=PR))
        assert_that(
            wrote, equal_to([actions.Write(do=A.UNDRAFT, number=3, node="NODE")])
        )

    def test_update_branch(self) -> None:
        _, wrote = ran(A.UPDATE_BRANCH, s.Conflict(pr=PR))
        assert_that(wrote, equal_to([actions.Write(do=A.UPDATE_BRANCH, number=3)]))

    def test_dispatch(self) -> None:
        _, wrote = ran(A.DISPATCH, s.DraftNeedsE2E(pr=PR))
        assert_that(wrote, equal_to([actions.Write(do=A.DISPATCH, branch="br")]))

    def test_push(self) -> None:
        _, wrote = ran(A.PUSH, s.Rejected(pr=PR, reasons=[]))
        assert_that(wrote, equal_to([actions.Write(do=A.PUSH, number=3, branch="br")]))

    def test_ruling(self) -> None:
        ask = actions.Ask(text="Opus ruling\nRuling: do these steps")
        _, wrote = ran(A.RULING, s.RejectedAgain(pr=PR, reasons=[]), ask)
        assert_that(wrote[0].text, equal_to(ask.text))

    def test_pr_create(self) -> None:
        state = s.TicketNeedsPr(number=9, title="Title")
        _, wrote = ran(A.PR_CREATE, state, actions.Ask(branch="work"))
        assert_that(
            wrote,
            equal_to(
                [actions.Write(do=A.PR_CREATE, number=9, text="Title", branch="work")]
            ),
        )

    def test_plan_check(self) -> None:
        ask = actions.Ask(verdict=s.Verdict.REFUSED)
        _, wrote = ran(A.PLAN_CHECK, s.PlanUnchecked(pr=PR), ask)
        assert_that(wrote[0].text, equal_to("Plan check\nPlan check: refused"))

    def test_report(self) -> None:
        state = s.RulingOwner(pr=PR, words="escalate")
        out, wrote = ran(A.REPORT, state)
        assert_that(out, equal_to(actions.Reported(brief=briefs.brief(state))))
        assert_that(wrote, equal_to([]))

    def test_file_ticket(self) -> None:
        spy = Spy()
        out = actions.file_ticket(actions.Ask(text="T"), spy)
        assert_that(out, equal_to(actions.Done(do=A.FILE_TICKET)))
        assert_that(spy.writes[0].text, equal_to("T"))


class TestReview(unittest.TestCase):
    def text(self, ask: actions.Ask) -> str:
        _, wrote = ran(A.REVIEW, s.Unreviewed(pr=PR, subject=SUBJECT), ask)
        return wrote[0].text

    def test_approved_plan_only(self) -> None:
        text = self.text(actions.Ask(text="why"))
        assert_that(text, contains_string("of head " + "h" * 40 + ": approved"))
        assert_that(text, contains_string("Plan: approved"))
        assert_that("Verdict:" in text, equal_to(False))
        assert_that(text, contains_string("Ticket: o/r#7 t1"))
        assert_that(text, contains_string("Plan-digest: p1"))
        assert_that(text, contains_string("Body: b1"))
        assert_that(text.endswith("\n\nwhy"), equal_to(True))

    def test_both_graded(self) -> None:
        ask = actions.Ask(execution=[s.Grade.CHANGES_NEEDED])
        text = self.text(ask)
        assert_that(text, contains_string(": changes needed"))
        assert_that(text, contains_string("Execution: changes needed"))
        assert_that(text, contains_string("Verdict: changes needed"))

    def test_composed_review_is_read_back(self) -> None:
        state = parse.pull(w.texts(thread=[w.PLAN_OK]), "o/r", 3)
        assert isinstance(state, s.Unreviewed)
        ask = actions.Ask(execution=[s.Grade.APPROVED], text="ok")
        spy = Spy()
        actions.run(A.REVIEW, state, ask, spy)
        again = parse.pull(w.texts(thread=[w.PLAN_OK, spy.writes[0].text]), "o/r", 3)
        assert_that(again, equal_to(s.Mergeable(pr=state.pr)))
