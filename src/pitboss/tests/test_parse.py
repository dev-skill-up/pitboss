"""The parser: one state for each case, Unparseable for each unknown."""

import json
import unittest

from hamcrest import assert_that, equal_to, has_length, instance_of

from pitboss import digests, parse
from pitboss import states as s

from . import world


class TestHeld(unittest.TestCase):
    """States."""

    def test_mergeable(self) -> None:
        """Mergeable."""
        assert_that(world.state(), instance_of(s.Mergeable))

    def test_handle(self) -> None:
        """Handle."""
        found = world.state()
        assert isinstance(found, s.Mergeable)
        assert_that(found.pr.number, equal_to(3))
        assert_that(found.pr.head, equal_to(world.HEAD))
        assert_that(found.pr.branch, equal_to("branch"))
        assert_that(found.pr.fixes, equal_to([s.Ref(repo="o/r", number=7)]))

    def test_hold_label(self) -> None:
        """Hold label."""
        found = world.state(labels=[{"name": "hold"}])
        assert isinstance(found, s.Held)
        assert_that(found.why, equal_to("hold label"))  # noqa: SLD801
        assert_that(found.waiting, equal_to("merge"))  # noqa: SLD801

    def test_hold_gate(self) -> None:  # noqa: SLD801
        """Hold gate."""
        found = parse.pull(world.texts(), "o/r", 3, parse.Gates(hold=True))
        assert isinstance(found, s.Held)
        assert_that(found.why, equal_to("hold"))  # noqa: SLD801

    def test_pressure_holds_merge(self) -> None:  # noqa: SLD801
        """Pressure holds merge."""
        found = parse.pull(world.texts(), "o/r", 3, parse.Gates(pressure=True))
        assert isinstance(found, s.Held)
        assert_that(found.why, equal_to("runner pressure"))  # noqa: SLD801

    def test_pressure_holds_dispatch_not_undraft(self) -> None:
        """Pressure holds dispatch not undraft."""
        gates = parse.Gates(pressure=True)
        e2e = parse.pull(world.texts(draft=True, changed=["e2e/a"]), "o/r", 3, gates)
        plain = parse.pull(world.texts(draft=True), "o/r", 3, gates)
        assert_that(e2e, instance_of(s.Held))
        assert_that(plain, instance_of(s.DraftApproved))  # noqa: SLD801

    def test_hold_holds_undraft(self) -> None:
        """Hold holds undraft."""
        found = parse.pull(world.texts(draft=True), "o/r", 3, parse.Gates(hold=True))
        assert isinstance(found, s.Held)
        assert_that(found.waiting, equal_to("undraft"))  # noqa: SLD801

    def test_pending_is_not_held(self) -> None:
        """Pending is not held."""
        gates = parse.Gates(hold=True)
        found = parse.pull(world.texts(run=[("ci", "queued", None)]), "o/r", 3, gates)
        assert_that(found, instance_of(s.ChecksPending))

    def test_tickets_in_the_subject(self) -> None:
        """Tickets in the subject."""
        text = json.dumps([{"number": 7, "body": "hello"}])
        ref = s.Ref(repo="o/r", number=7)
        found = parse.pull(
            parse.Texts(
                pull=world.pull(),
                comments=world.comments(world.PLAN_OK),
                checks=world.checks(*world.GREEN),  # noqa: SLD801
                files=world.files(),
                tickets=[(ref, text)],
            ),
            "o/r",
            3,
        )
        assert isinstance(found, s.Unreviewed)
        assert_that(
            found.subject.tickets, equal_to([(ref, digests.text_digest("hello"))])
        )

    def test_ticket_unreadable(self) -> None:
        """Ticket unreadable."""
        ref = s.Ref(repo="o/r", number=7)  # noqa: SLD801
        found = parse.pull(
            parse.Texts(
                pull=world.pull(),
                comments="[]",
                checks="[]",
                files="[]",
                tickets=[(ref, "[]")],
            ),
            "o/r",
            3,
        )
        assert_that(
            world.why(found), equal_to((s.Source.ISSUE, "object"))  # noqa: SLD801
        )  # noqa: SLD801

    def test_ruling_steps(self) -> None:
        """Ruling steps."""
        found = world.state(
            thread=[world.review(), "Opus ruling\nRuling: do these steps first"]
        )
        assert_that(found, instance_of(s.RulingSteps))  # noqa: SLD801


class TestGated(unittest.TestCase):
    """States."""

    def test_ruling_owner(self) -> None:
        """Ruling owner."""
        found = world.state(  # noqa: SLD801
            thread=["Opus ruling\nRuling: escalate to the owner"]
        )  # noqa: SLD801
        assert isinstance(found, s.RulingOwner)
        assert_that(found.words, equal_to("escalate to the owner"))

    def test_no_sections(self) -> None:
        """No sections."""
        found = world.state(body="## Plan\nx\n")
        assert isinstance(found, s.NoSections)
        assert_that(found.missing, equal_to(["Execution"]))

    def test_no_body(self) -> None:
        """No body."""
        found = world.state(body=None)
        assert isinstance(found, s.NoSections)
        assert_that(found.missing, equal_to(["Plan", "Execution"]))

    def test_conflict(self) -> None:
        """Conflict."""
        assert_that(world.state(mergeable_state="dirty"), instance_of(s.Conflict))

    def test_check_red(self) -> None:
        """Check red."""
        found = world.state(run=[("ci", "completed", "failure")])  # noqa: SLD801
        assert isinstance(found, s.CheckRed)
        assert_that(found.failed, equal_to(["ci"]))

    def test_plan_unchecked(self) -> None:
        """Plan unchecked."""
        assert_that(world.state(thread=[]), instance_of(s.PlanUnchecked))

    def test_plan_refused(self) -> None:
        """Plan refused."""
        found = world.state(thread=[world.PLAN_NO])
        assert isinstance(found, s.PlanRefused)
        assert_that(found.grounds, equal_to("thin"))

    def test_plan_checked_again(self) -> None:
        """Plan checked again."""
        found = world.state(thread=[world.PLAN_NO, world.PLAN_OK])
        assert_that(found, instance_of(s.Unreviewed))  # noqa: SLD801

    def test_unreviewed(self) -> None:
        """Unreviewed."""
        found = world.state(thread=[world.PLAN_OK])  # noqa: SLD801
        assert isinstance(found, s.Unreviewed)
        assert_that(found.subject.plan_digest, equal_to(world.PLAN))

    def test_review_of_other_head(self) -> None:
        """Review of other head."""
        found = world.state(  # noqa: SLD801
            thread=[world.PLAN_OK, world.review(head="b" * 40)]
        )  # noqa: SLD801
        assert_that(found, instance_of(s.Unreviewed))  # noqa: SLD801

    def test_abbreviated_head(self) -> None:  # noqa: SLD801
        """Abbreviated head."""
        found = world.state(  # noqa: SLD801
            thread=[world.PLAN_OK, world.review(head="aaaaaaa")]  # noqa: SLD801
        )  # noqa: SLD801
        assert_that(found, instance_of(s.Mergeable))  # noqa: SLD801


class TestGraded(unittest.TestCase):
    """States."""

    def test_plan_edited(self) -> None:
        """Plan edited."""
        found = world.state(  # noqa: SLD801
            thread=[world.PLAN_OK, world.review(digest="0" * 16)]
        )  # noqa: SLD801
        assert isinstance(found, s.PlanEdited)
        assert_that(found.pinned, equal_to("0" * 16))

    def test_plan_only_review_of_a_ready_pr_needs_the_execution_reviewed(self) -> None:
        """A review that grades no Execution leaves a ready PR unreviewed."""
        found = world.state(
            thread=[world.PLAN_OK, world.review(execution=None)]  # noqa: SLD801
        )  # noqa: SLD801
        assert_that(found, instance_of(s.Unreviewed))  # noqa: SLD801

    def test_plan_only_review_of_a_draft_is_approved_as_a_draft(self) -> None:
        """A draft whose Plan is approved goes on to ready."""
        found = world.state(
            draft=True,
            thread=[world.PLAN_OK, world.review(execution=None)],  # noqa: SLD801
        )
        assert_that(found, instance_of(s.DraftApproved))  # noqa: SLD801

    def test_nothing_graded(self) -> None:
        """Nothing graded."""
        found = world.state(
            thread=[world.PLAN_OK, world.review(plan=None, execution=None)]
        )
        assert_that(found, instance_of(s.Unreviewed))  # noqa: SLD801

    def test_rejected(self) -> None:
        """Rejected."""
        found = world.state(  # noqa: SLD801
            thread=[  # noqa: SLD801
                world.PLAN_OK,
                world.review(execution="changes needed"),
            ]  # noqa: SLD801
        )  # noqa: SLD801
        assert isinstance(found, s.Rejected)
        assert_that(found.reasons, equal_to(["because"]))

    def test_rejected_again(self) -> None:
        """Rejected again."""
        bad = world.review(execution="changes needed")
        found = world.state(thread=[world.PLAN_OK, bad, bad])
        assert isinstance(found, s.RejectedAgain)
        assert_that(found.reasons, has_length(2))

    def test_draft_approved(self) -> None:
        """Draft approved."""
        assert_that(world.state(draft=True), instance_of(s.DraftApproved))

    def test_draft_needs_e2e(self) -> None:
        """Draft needs e2e."""
        found = world.state(draft=True, changed=["e2e/a.spec"])
        assert_that(found, instance_of(s.DraftNeedsE2E))  # noqa: SLD801

    def test_draft_with_e2e_label(self) -> None:
        """Draft with e2e label."""
        found = world.state(draft=True, changed=["e2e/a"], labels=[{"name": "e2e"}])
        assert_that(found, instance_of(s.DraftApproved))  # noqa: SLD801

    def test_draft_whose_e2e_ran_green_is_approved(self) -> None:
        """An e2e group that succeeded at the head, whenever it ran, is the e2e run."""
        found = world.state(
            draft=True,
            changed=["e2e/a.spec"],
            run=[
                ("ci", "completed", "success"),
                ("e2e (perf)", "completed", "success"),
            ],
        )
        assert_that(found, instance_of(s.DraftApproved))  # noqa: SLD801

    def test_draft_whose_e2e_was_skipped_needs_it(self) -> None:
        """A skipped e2e job, or a job that is not e2e, is not a run of it."""
        found = world.state(
            draft=True,
            changed=["e2e/a.spec"],
            run=[
                ("e2e (${{ matrix.group }})", "completed", "skipped"),
                ("e2e-lint", "completed", "success"),
                ("e2e (perf)", "in_progress", None),
            ],
        )
        assert_that(found, instance_of(s.DraftNeedsE2E))  # noqa: SLD801

    def test_draft_whose_e2e_failed_is_red(self) -> None:
        """A failed e2e group is a failed check."""
        found = world.state(
            draft=True,
            changed=["e2e/a.spec"],
            run=[("e2e (perf)", "completed", "failure")],
        )
        assert_that(found, instance_of(s.CheckRed))  # noqa: SLD801

    def test_checks_pending(self) -> None:
        """Checks pending."""
        found = world.state(run=[("ci", "in_progress", None)])  # noqa: SLD801
        assert isinstance(found, s.ChecksPending)
        assert_that(found.pending, equal_to(["ci"]))

    def test_no_checks(self) -> None:
        """No checks."""
        assert_that(world.state(run=[]), instance_of(s.ChecksPending))

    def test_untrusted_comment_ignored(self) -> None:
        """Untrusted comment ignored."""
        found = parse.pull(
            parse.Texts(
                pull=world.pull(),
                comments=world.comments(world.review(), who="CONTRIBUTOR"),
                checks=world.checks(*world.GREEN),  # noqa: SLD801
                files=world.files(),
            ),
            "o/r",
            3,
        )
        assert_that(found, instance_of(s.PlanUnchecked))
