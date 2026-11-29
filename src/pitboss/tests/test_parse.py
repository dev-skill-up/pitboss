"""The parser: one state for each case, Unparseable for each unknown."""

import json
import unittest

from hamcrest import assert_that, equal_to, has_length, instance_of, is_

from pitboss import digests, parse, reading, tickets
from pitboss import states as s

from . import world


def state(**kw: object) -> s.PullState | s.Unparseable:
    """Parse a PR made by the world builder.

    Args:
        **kw: what ``world.texts`` takes.

    Returns:
        The state.
    """
    return parse.pull(world.texts(**kw), "o/r", 3)  # type: ignore[arg-type]


def why(found: object) -> tuple[s.Source, str]:
    """Say what an Unparseable names.

    Args:
        found: an Unparseable.

    Returns:
        Its source and field.
    """
    assert isinstance(found, s.Unparseable)
    return found.source, found.field


class TestStates(unittest.TestCase):
    """States."""

    def test_mergeable(self) -> None:
        """Mergeable."""
        assert_that(state(), instance_of(s.Mergeable))

    def test_handle(self) -> None:
        """Handle."""
        found = state()
        assert isinstance(found, s.Mergeable)
        assert_that(found.pr.number, equal_to(3))
        assert_that(found.pr.head, equal_to(world.HEAD))
        assert_that(found.pr.branch, equal_to("branch"))
        assert_that(found.pr.node, equal_to("NODE"))
        assert_that(found.pr.fixes, equal_to([s.Ref(repo="o/r", number=7)]))

    def test_hold_label(self) -> None:
        """Hold label."""
        found = state(labels=[{"name": "hold"}])
        assert isinstance(found, s.Held)
        assert_that(found.why, equal_to("hold label"))
        assert_that(found.waiting, equal_to("merge"))

    def test_hold_gate(self) -> None:
        """Hold gate."""
        found = parse.pull(world.texts(), "o/r", 3, parse.Gates(hold=True))
        assert isinstance(found, s.Held)
        assert_that(found.why, equal_to("hold"))

    def test_pressure_holds_merge(self) -> None:
        """Pressure holds merge."""
        found = parse.pull(world.texts(), "o/r", 3, parse.Gates(pressure=True))
        assert isinstance(found, s.Held)
        assert_that(found.why, equal_to("runner pressure"))

    def test_pressure_holds_dispatch_not_undraft(self) -> None:
        """Pressure holds dispatch not undraft."""
        gates = parse.Gates(pressure=True)
        e2e = parse.pull(world.texts(draft=True, changed=["e2e/a"]), "o/r", 3, gates)
        plain = parse.pull(world.texts(draft=True), "o/r", 3, gates)
        assert_that(e2e, instance_of(s.Held))
        assert_that(plain, instance_of(s.DraftApproved))

    def test_hold_holds_undraft(self) -> None:
        """Hold holds undraft."""
        found = parse.pull(world.texts(draft=True), "o/r", 3, parse.Gates(hold=True))
        assert isinstance(found, s.Held)
        assert_that(found.waiting, equal_to("undraft"))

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
                checks=world.checks(*world.GREEN),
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
        ref = s.Ref(repo="o/r", number=7)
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
        assert_that(why(found), equal_to((s.Source.ISSUE, "object")))

    def test_ruling_steps(self) -> None:
        """Ruling steps."""
        found = state(
            thread=[world.review(), "Opus ruling\nRuling: do these steps first"]
        )
        assert_that(found, instance_of(s.RulingSteps))

    def test_ruling_owner(self) -> None:
        """Ruling owner."""
        found = state(thread=["Opus ruling\nRuling: escalate to the owner"])
        assert isinstance(found, s.RulingOwner)
        assert_that(found.words, equal_to("escalate to the owner"))

    def test_no_sections(self) -> None:
        """No sections."""
        found = state(body="## Plan\nx\n")
        assert isinstance(found, s.NoSections)
        assert_that(found.missing, equal_to(["Execution"]))

    def test_no_body(self) -> None:
        """No body."""
        found = state(body=None)
        assert isinstance(found, s.NoSections)
        assert_that(found.missing, equal_to(["Plan", "Execution"]))

    def test_conflict(self) -> None:
        """Conflict."""
        assert_that(state(mergeable_state="dirty"), instance_of(s.Conflict))

    def test_check_red(self) -> None:
        """Check red."""
        found = state(run=[("ci", "completed", "failure")])
        assert isinstance(found, s.CheckRed)
        assert_that(found.failed, equal_to(["ci"]))

    def test_plan_unchecked(self) -> None:
        """Plan unchecked."""
        assert_that(state(thread=[]), instance_of(s.PlanUnchecked))

    def test_plan_refused(self) -> None:
        """Plan refused."""
        found = state(thread=[world.PLAN_NO])
        assert isinstance(found, s.PlanRefused)
        assert_that(found.grounds, equal_to("thin"))

    def test_plan_checked_again(self) -> None:
        """Plan checked again."""
        found = state(thread=[world.PLAN_NO, world.PLAN_OK])
        assert_that(found, instance_of(s.Unreviewed))

    def test_unreviewed(self) -> None:
        """Unreviewed."""
        found = state(thread=[world.PLAN_OK])
        assert isinstance(found, s.Unreviewed)
        assert_that(found.subject.plan_digest, equal_to(world.PLAN))

    def test_review_of_other_head(self) -> None:
        """Review of other head."""
        found = state(thread=[world.PLAN_OK, world.review(head="b" * 40)])
        assert_that(found, instance_of(s.Unreviewed))

    def test_abbreviated_head(self) -> None:
        """Abbreviated head."""
        found = state(thread=[world.PLAN_OK, world.review(head="aaaaaaa")])
        assert_that(found, instance_of(s.Mergeable))

    def test_plan_edited(self) -> None:
        """Plan edited."""
        found = state(thread=[world.PLAN_OK, world.review(digest="0" * 16)])
        assert isinstance(found, s.PlanEdited)
        assert_that(found.pinned, equal_to("0" * 16))

    def test_plan_approved(self) -> None:
        """Plan approved."""
        found = state(
            thread=[world.PLAN_OK, world.review(execution=None, grounds="fix it")]
        )
        assert isinstance(found, s.PlanApproved)
        assert_that(found.issues, equal_to(["fix it"]))

    def test_nothing_graded(self) -> None:
        """Nothing graded."""
        found = state(thread=[world.PLAN_OK, world.review(plan=None, execution=None)])
        assert_that(found, instance_of(s.Unreviewed))

    def test_rejected(self) -> None:
        """Rejected."""
        found = state(thread=[world.PLAN_OK, world.review(execution="changes needed")])
        assert isinstance(found, s.Rejected)
        assert_that(found.reasons, equal_to(["because"]))

    def test_rejected_again(self) -> None:
        """Rejected again."""
        bad = world.review(execution="changes needed")
        found = state(thread=[world.PLAN_OK, bad, bad])
        assert isinstance(found, s.RejectedAgain)
        assert_that(found.reasons, has_length(2))

    def test_draft_approved(self) -> None:
        """Draft approved."""
        assert_that(state(draft=True), instance_of(s.DraftApproved))

    def test_draft_needs_e2e(self) -> None:
        """Draft needs e2e."""
        found = state(draft=True, changed=["e2e/a.spec"])
        assert_that(found, instance_of(s.DraftNeedsE2E))

    def test_draft_with_e2e_label(self) -> None:
        """Draft with e2e label."""
        found = state(draft=True, changed=["e2e/a"], labels=[{"name": "e2e"}])
        assert_that(found, instance_of(s.DraftApproved))

    def test_checks_pending(self) -> None:
        """Checks pending."""
        found = state(run=[("ci", "in_progress", None)])
        assert isinstance(found, s.ChecksPending)
        assert_that(found.pending, equal_to(["ci"]))

    def test_no_checks(self) -> None:
        """No checks."""
        assert_that(state(run=[]), instance_of(s.ChecksPending))

    def test_untrusted_comment_ignored(self) -> None:
        """Untrusted comment ignored."""
        found = parse.pull(
            parse.Texts(
                pull=world.pull(),
                comments=world.comments(world.review(), who="CONTRIBUTOR"),
                checks=world.checks(*world.GREEN),
                files=world.files(),
            ),
            "o/r",
            3,
        )
        assert_that(found, instance_of(s.PlanUnchecked))


class TestUnparseable(unittest.TestCase):
    """Unparseable."""

    def test_not_json(self) -> None:
        """Not json."""
        found = parse.pull(
            parse.Texts(pull="x", comments="[]", checks="[]", files="[]"), "o/r", 3
        )
        assert_that(why(found), equal_to((s.Source.PULL, "json")))

    def test_not_a_list(self) -> None:
        """Not a list."""
        assert_that(why(parse.open_numbers("{}")), equal_to((s.Source.LIST, "pages")))

    def test_page_not_object(self) -> None:
        """Page not object."""
        assert_that(why(parse.open_numbers("[1]")), equal_to((s.Source.LIST, "page")))

    def test_envelope_not_list(self) -> None:
        """Envelope not list."""
        found = state(run=[])
        assert_that(found, instance_of(s.ChecksPending))
        text = '[{"check_runs": 1}]'
        found = parse.pull(
            parse.Texts(pull=world.pull(), comments="[]", checks=text, files="[]"),
            "o/r",
            3,
        )
        assert_that(why(found), equal_to((s.Source.CHECKS, "check_runs")))

    def test_number_missing(self) -> None:
        """Number missing."""
        assert_that(why(state(number=None)), equal_to((s.Source.PULL, "number")))

    def test_number_is_a_flag(self) -> None:
        """Number is a flag."""
        assert_that(why(state(number=True)), equal_to((s.Source.PULL, "number")))

    def test_head_missing(self) -> None:
        """Head missing."""
        assert_that(why(state(head=None)), equal_to((s.Source.PULL, "head")))

    def test_draft_missing(self) -> None:
        """Draft missing."""
        assert_that(why(state(draft="yes")), equal_to((s.Source.PULL, "draft")))

    def test_unknown_mergeable_state(self) -> None:
        """Unknown mergeable state."""
        found = state(mergeable_state="weird")
        assert_that(why(found), equal_to((s.Source.PULL, "mergeable_state")))

    def test_body_not_text(self) -> None:
        """Body not text."""
        assert_that(why(state(body=5)), equal_to((s.Source.PULL, "body")))

    def test_labels_not_a_list(self) -> None:
        """Labels not a list."""
        assert_that(why(state(labels=5)), equal_to((s.Source.PULL, "labels")))

    def test_unknown_check_status(self) -> None:
        """Unknown check status."""
        found = state(run=[("ci", "weird", None)])
        assert_that(why(found), equal_to((s.Source.CHECKS, "status")))

    def test_unknown_check_conclusion(self) -> None:
        """Unknown check conclusion."""
        found = state(run=[("ci", "completed", "weird")])
        assert_that(why(found), equal_to((s.Source.CHECKS, "conclusion")))

    def test_unknown_association(self) -> None:
        """Unknown association."""
        found = parse.pull(
            parse.Texts(
                pull=world.pull(),
                comments=world.comments("x", who="ALIEN"),
                checks="[]",
                files="[]",
            ),
            "o/r",
            3,
        )
        assert_that(why(found), equal_to((s.Source.COMMENTS, "author_association")))

    def test_unknown_plan_grade(self) -> None:
        """Unknown plan grade."""
        found = state(thread=[world.review(plan="maybe")])
        assert_that(why(found), equal_to((s.Source.COMMENTS, "Plan")))

    def test_unknown_verdict_grade(self) -> None:
        """Unknown verdict grade."""
        found = state(thread=[world.review(execution="fine")])
        assert_that(why(found), equal_to((s.Source.COMMENTS, "Verdict")))

    def test_unknown_header_grade(self) -> None:
        """Unknown header grade."""
        text = f"Independent review (x) of head {world.HEAD}: perhaps"
        assert_that(why(state(thread=[text])), equal_to((s.Source.COMMENTS, "grade")))

    def test_review_without_head(self) -> None:
        """Review without head."""
        found = state(thread=["Independent review of nothing"])
        assert_that(why(found), equal_to((s.Source.COMMENTS, "head")))

    def test_bad_plan_digest(self) -> None:
        """Bad plan digest."""
        found = state(thread=[world.review(digest="XYZ")])
        assert_that(why(found), equal_to((s.Source.COMMENTS, "Plan-digest")))

    def test_ruling_without_line(self) -> None:
        """Ruling without line."""
        found = state(thread=["Opus ruling"])
        assert_that(why(found), equal_to((s.Source.COMMENTS, "Ruling")))

    def test_ruling_unknown_words(self) -> None:
        """Ruling unknown words."""
        found = state(thread=["Opus ruling\nRuling: shrug"])
        assert_that(why(found), equal_to((s.Source.COMMENTS, "Ruling")))

    def test_plan_check_without_line(self) -> None:
        """Plan check without line."""
        found = state(thread=["Plan check"])
        assert_that(why(found), equal_to((s.Source.COMMENTS, "Plan check")))

    def test_plan_check_unknown_word(self) -> None:
        """Plan check unknown word."""
        found = state(thread=["Plan check\nPlan check: maybe"])
        assert_that(why(found), equal_to((s.Source.COMMENTS, "Plan check")))

    def test_file_without_name(self) -> None:
        """File without name."""
        found = parse.pull(
            parse.Texts(
                pull=world.pull(), comments="[]", checks="[]", files='[[{"x": 1}]]'
            ),
            "o/r",
            3,
        )
        assert_that(why(found), equal_to((s.Source.FILES, "filename")))

    def test_value_is_cut_short(self) -> None:
        """Value is cut short."""
        found = state(mergeable_state="w" * 500)
        assert isinstance(found, s.Unparseable)
        assert_that(len(found.value) <= 80, is_(True))

    def test_decode_says_bad(self) -> None:
        """Decode says bad."""
        with self.assertRaises(reading.Bad):
            reading.decode(s.Source.PULL, "x")


class TestLists(unittest.TestCase):
    """Lists."""

    def test_numbers(self) -> None:
        """Numbers."""
        text = json.dumps([[{"number": 1}, {"number": 2}]])
        assert_that(parse.open_numbers(text), equal_to([1, 2]))

    def test_tickets(self) -> None:
        """Tickets."""
        text = json.dumps(
            [
                [
                    {"number": 7, "state": "open", "title": "t"},
                    {"number": 8, "state": "closed", "title": "u"},
                    {"number": 9, "state": "open", "title": "v"},
                    {"number": 10, "state": "open", "pull_request": {}},
                ]
            ]
        )
        pulls = [state()]
        found = tickets.ticket_states(text, "o/r", pulls)
        assert_that(
            found,
            equal_to(
                [
                    s.TicketHasPr(number=7, pull=3),
                    s.TicketClosed(number=8),
                    s.TicketNeedsPr(number=9, title="v"),
                ]
            ),
        )

    def test_unparseable_pull_holds_tickets_back(self) -> None:
        """Unparseable pull holds tickets back."""
        text = json.dumps([[{"number": 9, "state": "open", "title": "v"}]])
        found = tickets.ticket_states(text, "o/r", [state(draft=1)])
        assert_that(why(found[0]), equal_to((s.Source.PULL, "fixes")))

    def test_ticket_state_unknown(self) -> None:
        """Ticket state unknown."""
        text = json.dumps([[{"number": 9, "state": "weird"}]])
        found = tickets.ticket_states(text, "o/r", [])
        assert_that(why(found[0]), equal_to((s.Source.ISSUE, "state")))

    def test_ticket_without_number(self) -> None:
        """Ticket without number."""
        found = tickets.ticket_states(json.dumps([[{"state": "open"}]]), "o/r", [])
        assert isinstance(found[0], s.Unparseable)
        assert_that(found[0].number, equal_to(0))

    def test_tickets_not_json(self) -> None:
        """Tickets not json."""
        assert_that(
            why(tickets.ticket_states("x", "o/r", [])[0]),
            equal_to((s.Source.ISSUE, "json")),
        )

    def test_issue(self) -> None:
        """Issue."""
        text = json.dumps([{"number": 9, "state": "open", "title": None}])
        found = tickets.issue(text, "o/r", 9, [])
        assert_that(found, equal_to(s.TicketNeedsPr(number=9, title="")))

    def test_issue_unreadable(self) -> None:
        """Issue unreadable."""
        assert_that(
            why(tickets.issue("[]", "o/r", 9, [])), equal_to((s.Source.ISSUE, "object"))
        )

    def test_head_of(self) -> None:
        """Head of."""
        assert_that(parse.head_of(world.pull()), equal_to(world.HEAD))
        assert_that(parse.head_of("[]"), equal_to(""))

    def test_refs_of(self) -> None:
        """Refs of."""
        ref = s.Ref(repo="o/r", number=7)
        assert_that(parse.refs_of(world.pull(), "o/r"), equal_to([ref]))
        assert_that(parse.refs_of("[]", "o/r"), equal_to([]))


class TestDigests(unittest.TestCase):
    """Digests."""

    def test_text_digest_ignores_line_endings(self) -> None:
        """Text digest ignores line endings."""
        assert_that(
            digests.text_digest("a\r\nb \n"), equal_to(digests.text_digest("a\nb"))
        )

    def test_expanded_block_collapses_to_its_command(self) -> None:
        """Expanded block collapses to its command."""
        inside = "$ ls\nfile\n"
        block = f"```pitboss-expand sha256={digests.text_digest(inside)}\n{inside}```"
        long = f"## Plan\n{block}\n"
        short = "## Plan\n$ ls\n"
        assert_that(digests.plan_digests(long), equal_to(digests.plan_digests(short)))

    def test_expanded_block_with_wrong_digest_stays(self) -> None:
        """Expanded block with wrong digest stays."""
        block = "```pitboss-expand sha256=" + "0" * 16 + "\n$ ls\nfile\n```"
        assert_that(
            digests.plan_digests(f"## Plan\n{block}\n"),
            is_(equal_to(digests.plan_digests(f"## Plan\n{block}\n"))),
        )
        assert_that(
            digests.plan_digests(f"## Plan\n{block}\n")
            != digests.plan_digests("## Plan\n$ ls\n"),
            is_(True),
        )

    def test_run_ids_dropped(self) -> None:
        """Run ids dropped."""
        one = "## Plan\nhttps://github.com/o/r/actions/runs/1/job/2\n"
        two = "## Plan\nhttps://github.com/o/r/actions/runs/3/job/4\n"
        assert_that(
            digests.plan_digests(one)[0], equal_to(digests.plan_digests(two)[0])
        )
        assert_that(
            digests.plan_digests(one)[1] != digests.plan_digests(two)[1], is_(True)
        )

    def test_no_plan(self) -> None:
        """No plan."""
        assert_that(digests.plan_digests("nothing"), equal_to([]))


class TestOne(unittest.TestCase):
    """One."""

    def test_empty_pull(self) -> None:
        """Empty pull."""
        found = parse.pull(
            parse.Texts(pull="[]", comments="[]", checks="[]", files="[]"), "o/r", 3
        )
        assert_that(why(found), equal_to((s.Source.PULL, "object")))
