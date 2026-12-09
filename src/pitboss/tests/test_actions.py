"""Actions write what their state carries; reviews and plan checks are composed."""

import unittest

import pitboss.blocking as blocking
import pitboss.outcomes as outcomes
from pitboss import actions, briefs, dispatch, filing, machine, parse
from pitboss import states as s
import pitboss.ticket_states as ticket_states
import pitboss.handles as handles
import pitboss.kinds as kinds
from pitboss.outcomes import Refused
from pitboss.kinds import Action as Verb, Tag

from . import world
from . import doubles as dbl
from . import patterns as pat
from hamcrest import assert_that, contains_string

from .patterns import approving, has, typed, same, written, narrowed


def ask_on() -> actions.Ask:
    """Ask for the one item.

    Returns:
        The ask.
    """
    return actions.Ask(on=(dbl.REF,))


class TestActions(unittest.TestCase):
    """Actions."""

    def test_merge(self) -> None:
        """Merge."""
        out, wrote = pat.ran(Verb.MERGE, dbl.mergeable(dbl.PR))
        same(out, actions.Done(do=Verb.MERGE))
        same(wrote, [actions.Write(do=Verb.MERGE, number=3)])

    def test_a_state_the_action_does_not_take_is_refused(self) -> None:
        """An action given a state it was not written for writes nothing."""
        out, wrote = pat.ran(Verb.UNDRAFT, dbl.mergeable(dbl.PR))
        same(
            out,
            Refused(do=Verb.UNDRAFT, why="the action does not take this state"),
        )
        same(wrote, [])

    def test_undraft(self) -> None:
        """Undraft."""
        _, wrote = pat.ran(Verb.UNDRAFT, s.DraftApproved(pr=dbl.PR))
        same(wrote, [actions.Write(do=Verb.UNDRAFT, number=3)])

    def test_update_branch(self) -> None:
        """Update branch."""
        _, wrote = pat.ran(Verb.UPDATE_BRANCH, s.Conflict(pr=dbl.PR))
        same(wrote, [actions.Write(do=Verb.UPDATE_BRANCH, number=3)])

    def test_dispatch(self) -> None:
        """Dispatch."""
        _, wrote = pat.ran(Verb.DISPATCH, s.DraftNeedsE2E(pr=dbl.PR))
        same(wrote, [actions.Write(do=Verb.DISPATCH, branch="br")])

    def test_push(self) -> None:
        """Push."""
        _, wrote = pat.ran(Verb.PUSH, s.Rejected(pr=dbl.PR, reasons=[]))
        same(
            wrote,
            [actions.Write(do=Verb.PUSH, number=3, branch="br", head=dbl.PR.head)],
        )

    def test_ruling(self) -> None:
        """Ruling."""
        ask = actions.Ask(text="go")
        _, wrote = pat.ran(
            Verb.RULING,
            s.RejectedAgain(pr=dbl.PR, reasons=[], subject=dbl.SUBJECT),
            ask,
        )
        same(
            wrote[0].text,
            f"Opus ruling at head {dbl.PR.head}.\n"
            "Ruling: do these steps\nBody: b1\n\ngo",
        )

    def test_pr_create(self) -> None:
        """Pr create."""
        state = ticket_states.TicketNeedsPr(number=9, form=world.form("Title"))
        _, wrote = pat.ran(Verb.PR_CREATE, state, actions.Ask(branch="work"))
        same(
            wrote,
            [actions.Write(do=Verb.PR_CREATE, number=9, text="Title", branch="work")],
        )

    def test_plan_check(self) -> None:
        """Plan check."""
        ask = actions.Ask(verdict=kinds.Verdict.REFUSED)
        _, wrote = pat.ran(
            Verb.PLAN_CHECK, s.PlanUnchecked(pr=dbl.PR, subject=dbl.SUBJECT), ask
        )
        same(wrote[0].text, "Plan check\nPlan check: refused\nPlan-digest: p1")

    def test_the_owner_is_told_in_a_comment(self) -> None:
        """An owner's state is said on its item, with the ruling."""
        state = s.RulingOwner(pr=dbl.PR, words="escalate")
        out, wrote = pat.ran(Verb.IMPOSSIBLE, state)
        same(out, actions.Done(do=Verb.IMPOSSIBLE))
        same([w.do for w in wrote], [Verb.NOTE])
        same(wrote[0].number, dbl.PR.number)
        assert_that(wrote[0].text, contains_string(briefs.brief(state)))
        assert_that(wrote[0].text, contains_string(machine.ruling_of(state)))

    def test_enqueue_says_how(self) -> None:
        """No REST call enables auto-merge, so the action says how."""
        state = s.Queueable(pr=dbl.PR, repo="o/r")
        got = pat.ran(Verb.ENQUEUE, state)
        same(got, (outcomes.Reported(brief=briefs.brief(state)), []))

    def test_file_ticket(self) -> None:
        """File ticket."""
        spy = dbl.Spy()
        out = filing.file_ticket(
            ticket_states.TicketNeedsPr(number=0, form=world.form("T")), spy
        )
        same(out, actions.Done(do=Verb.FILE_TICKET))
        wrote = spy.recorded[0]
        same((wrote.text, wrote.label), ("T", "p1"))
        has(wrote.body, "(evidence: `bats check`)")


UNGRADED = dbl.checked(actions.Ask())


class TestReview(unittest.TestCase):
    """Review."""

    def test_approved_plan_only(self) -> None:
        """Approved plan only."""
        _, wrote = pat.ran(
            Verb.REVIEW_PLAN,
            dbl.DRAFT_UNREVIEWED,
            dbl.checked(actions.Ask(text="why")),
        )
        text = wrote[0].text
        has(text, "of head " + "h" * 40 + ": approved")
        has(text, "Plan: approved")
        same("Verdict:" in text, False)
        has(text, "Ticket: o/r#7 t1")
        has(text, "Plan-digest: p1")
        has(text, "Body: b1")
        same(text.endswith("\n\nwhy"), True)

    def test_both_graded(self) -> None:
        """Both graded."""
        ask = dbl.checked(actions.Ask(execution=[kinds.Grade.CHANGES_NEEDED]))
        text = written(Verb.REVIEW, dbl.UNREVIEWED, ask)
        has(text, ": changes needed")
        has(text, "Execution: changes needed")
        has(text, "Verdict: changes needed")

    def test_composed_review_is_read_back(self) -> None:
        """Composed review is read back."""
        state = parse.pull(world.pull_texts(thread=[world.PLAN_OK]), "o/r", 3)
        state = narrowed(state, s.Subjected, Tag.UNREVIEWED)
        ask = dbl.checked(actions.Ask(execution=[kinds.Grade.APPROVED], text="ok"))
        spy = dbl.Spy()
        dispatch.run(Verb.REVIEW, state, ask, spy)
        again = parse.pull(
            world.pull_texts(thread=[world.PLAN_OK, spy.recorded[0].text]), "o/r", 3
        )
        same(again, dbl.mergeable(state.pr))


class TestRefusals(unittest.TestCase):
    """What a verb takes and needs."""

    def test_a_review_needs_the_execution(self) -> None:
        """A review of a ready PR with no Execution grade writes nothing."""
        out, wrote = pat.ran(Verb.REVIEW, dbl.UNREVIEWED, UNGRADED)
        same(out, Refused(do=Verb.REVIEW, why="REVIEW needs execution"))
        same(wrote, [])

    def test_a_plan_review_takes_no_execution(self) -> None:
        """The review of a draft grades no Execution."""
        ask = dbl.checked(approving())
        out, wrote = pat.ran(Verb.REVIEW_PLAN, dbl.DRAFT_UNREVIEWED, ask)
        typed(out, Refused)
        same(wrote, [])

    def test_block_writes_the_dependency(self) -> None:
        """The comment names each item."""
        spy = dbl.Spy()
        ask = actions.Ask(on=(dbl.REF, handles.Ref(repo="a/b", number=2)))
        out = actions.block(3, ask, spy)
        same(out, actions.Done(do=Verb.BLOCK))
        same(spy.recorded[0].number, 3)
        has(spy.recorded[0].text, "o/r#7, a/b#2")

    def test_block_ticket_writes_the_body(self) -> None:
        """The body gets the line before its Done-when, and the parser reads it."""
        spy = dbl.Spy()
        out = actions.block_ticket(3, "Text.\n\n## Done when\n\n- x\n", ask_on(), spy)
        same(out, actions.Done(do=Verb.BLOCK_TICKET))
        body = spy.recorded[0].body
        same(
            body,
            "Text.\n\nThis cannot be worked on until o/r#7.\n\n## Done when\n\n- x\n",
        )
        same(blocking.stated(body, "o/r"), [dbl.REF])

    def test_block_ticket_without_a_done_when_appends(self) -> None:
        """A body with no Done-when gets the line at its end; an empty one only it."""
        line = "This cannot be worked on until o/r#7.\n"
        for body, wanted in (("Text.", f"Text.\n\n{line}"), ("", line)):
            spy = dbl.Spy()
            actions.block_ticket(3, body, ask_on(), spy)
            same(spy.recorded[0].body, wanted)
