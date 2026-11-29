"""More of the parser's tests: bad inputs, lists and digests."""

import json
import unittest

from hamcrest import assert_that, equal_to, instance_of, is_

from pitboss import bad, digests, parse, reading, tickets
from pitboss import states as s

from . import world


class TestUnparseableInput(unittest.TestCase):
    """Unparseable."""

    def test_not_json(self) -> None:  # noqa: SLD801
        """Not json."""
        found = parse.pull(
            parse.Texts(pull="x", comments="[]", checks="[]", files="[]"), "o/r", 3
        )
        assert_that(world.why(found), equal_to((s.Source.PULL, "json")))  # noqa: SLD801

    def test_not_a_list(self) -> None:  # noqa: SLD801
        """Not a list."""
        assert_that(
            world.why(parse.open_numbers("{}")), equal_to((s.Source.LIST, "pages"))
        )

    def test_page_not_object(self) -> None:  # noqa: SLD801
        """Page not object."""
        assert_that(
            world.why(parse.open_numbers("[1]")), equal_to((s.Source.LIST, "page"))
        )

    def test_envelope_not_list(self) -> None:
        """Envelope not list."""
        found = world.state(run=[])
        assert_that(found, instance_of(s.ChecksPending))  # noqa: SLD801
        text = '[{"check_runs": 1}]'
        found = parse.pull(
            parse.Texts(pull=world.pull(), comments="[]", checks=text, files="[]"),
            "o/r",
            3,
        )
        assert_that(  # noqa: SLD801
            world.why(found), equal_to((s.Source.CHECKS, "check_runs"))
        )  # noqa: SLD801

    def test_number_missing(self) -> None:  # noqa: SLD801
        """Number missing."""
        assert_that(
            world.why(world.state(number=None)),
            equal_to((s.Source.PULL, "number")),  # noqa: SLD801
        )  # noqa: SLD801

    def test_number_is_a_flag(self) -> None:
        """Number is a flag."""
        assert_that(
            world.why(world.state(number=True)),
            equal_to((s.Source.PULL, "number")),  # noqa: SLD801
        )  # noqa: SLD801

    def test_head_missing(self) -> None:  # noqa: SLD801
        """Head missing."""
        assert_that(
            world.why(world.state(head=None)),
            equal_to((s.Source.PULL, "head")),  # noqa: SLD801
        )  # noqa: SLD801

    def test_draft_missing(self) -> None:
        """Draft missing."""
        assert_that(
            world.why(world.state(draft="yes")),
            equal_to((s.Source.PULL, "draft")),  # noqa: SLD801
        )  # noqa: SLD801

    def test_unknown_mergeable_state(self) -> None:
        """Unknown mergeable state."""
        found = world.state(mergeable_state="weird")
        assert_that(  # noqa: SLD801
            world.why(found),
            equal_to((s.Source.PULL, "mergeable_state")),  # noqa: SLD801
        )  # noqa: SLD801

    def test_body_not_text(self) -> None:  # noqa: SLD801
        """Body not text."""
        assert_that(
            world.why(world.state(body=5)),
            equal_to((s.Source.PULL, "body")),  # noqa: SLD801
        )  # noqa: SLD801

    def test_labels_not_a_list(self) -> None:  # noqa: SLD801
        """Labels not a list."""
        assert_that(
            world.why(world.state(labels=5)),
            equal_to((s.Source.PULL, "labels")),  # noqa: SLD801
        )  # noqa: SLD801

    def test_unknown_check_status(self) -> None:
        """Unknown check status."""
        found = world.state(run=[("ci", "weird", None)])  # noqa: SLD801
        assert_that(  # noqa: SLD801
            world.why(found), equal_to((s.Source.CHECKS, "status"))
        )  # noqa: SLD801

    def test_unknown_check_conclusion(self) -> None:
        """Unknown check conclusion."""
        found = world.state(run=[("ci", "completed", "weird")])  # noqa: SLD801
        assert_that(  # noqa: SLD801
            world.why(found), equal_to((s.Source.CHECKS, "conclusion"))
        )  # noqa: SLD801


class TestRefusals(unittest.TestCase):
    """Unparseable."""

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
        assert_that(  # noqa: SLD801
            world.why(found),
            equal_to((s.Source.COMMENTS, "author_association")),  # noqa: SLD801
        )  # noqa: SLD801

    def test_unknown_plan_grade(self) -> None:  # noqa: SLD801
        """Unknown plan grade."""
        found = world.state(thread=[world.review(plan="maybe")])
        assert_that(  # noqa: SLD801
            world.why(found), equal_to((s.Source.COMMENTS, "Plan"))  # noqa: SLD801
        )  # noqa: SLD801

    def test_unknown_verdict_grade(self) -> None:  # noqa: SLD801
        """Unknown verdict grade."""
        found = world.state(thread=[world.review(execution="fine")])
        assert_that(  # noqa: SLD801
            world.why(found), equal_to((s.Source.COMMENTS, "Verdict"))  # noqa: SLD801
        )  # noqa: SLD801

    def test_unknown_header_grade(self) -> None:
        """Unknown header grade."""
        text = f"Independent review (x) of head {world.HEAD}: perhaps"
        assert_that(
            world.why(world.state(thread=[text])),
            equal_to((s.Source.COMMENTS, "grade")),  # noqa: SLD801
        )  # noqa: SLD801

    def test_review_without_head(self) -> None:  # noqa: SLD801
        """Review without head."""
        found = world.state(thread=["Independent review of nothing"])  # noqa: SLD801
        assert_that(  # noqa: SLD801
            world.why(found), equal_to((s.Source.COMMENTS, "head"))  # noqa: SLD801
        )  # noqa: SLD801

    def test_bad_plan_digest(self) -> None:  # noqa: SLD801
        """Bad plan digest."""
        found = world.state(thread=[world.review(digest="XYZ")])
        assert_that(  # noqa: SLD801
            world.why(found),
            equal_to((s.Source.COMMENTS, "Plan-digest")),  # noqa: SLD801
        )  # noqa: SLD801

    def test_ruling_without_line(self) -> None:  # noqa: SLD801
        """Ruling without line."""
        found = world.state(thread=["Opus ruling"])  # noqa: SLD801
        assert_that(  # noqa: SLD801
            world.why(found), equal_to((s.Source.COMMENTS, "Ruling"))  # noqa: SLD801
        )  # noqa: SLD801

    def test_ruling_unknown_words(self) -> None:  # noqa: SLD801
        """Ruling unknown words."""
        found = world.state(thread=["Opus ruling\nRuling: shrug"])  # noqa: SLD801
        assert_that(  # noqa: SLD801
            world.why(found), equal_to((s.Source.COMMENTS, "Ruling"))  # noqa: SLD801
        )  # noqa: SLD801

    def test_plan_check_without_line(self) -> None:  # noqa: SLD801
        """Plan check without line."""
        found = world.state(thread=["Plan check"])  # noqa: SLD801
        assert_that(  # noqa: SLD801
            world.why(found),
            equal_to((s.Source.COMMENTS, "Plan check")),  # noqa: SLD801
        )  # noqa: SLD801

    def test_plan_check_unknown_word(self) -> None:  # noqa: SLD801
        """Plan check unknown word."""
        found = world.state(thread=["Plan check\nPlan check: maybe"])  # noqa: SLD801
        assert_that(  # noqa: SLD801
            world.why(found),
            equal_to((s.Source.COMMENTS, "Plan check")),  # noqa: SLD801
        )  # noqa: SLD801

    def test_file_without_name(self) -> None:
        """File without name."""
        found = parse.pull(
            parse.Texts(
                pull=world.pull(), comments="[]", checks="[]", files='[[{"x": 1}]]'
            ),
            "o/r",
            3,
        )
        assert_that(world.why(found), equal_to((s.Source.FILES, "filename")))

    def test_value_is_cut_short(self) -> None:
        """Value is cut short."""
        found = world.state(mergeable_state="w" * 500)
        assert isinstance(found, s.Unparseable)
        assert_that(len(found.value) <= 80, is_(True))

    def test_decode_says_bad(self) -> None:
        """Decode says bad."""
        with self.assertRaises(bad.Bad):
            reading.decode(s.Source.PULL, "x")


HIGH_LABEL = [{"name": "p1"}]
HIGH = {"labels": HIGH_LABEL}
NORMAL_LABEL = [{"name": "p2"}]
WANTED = [
    s.TicketHasPr(number=7, pull=3),
    s.TicketClosed(number=8),
    s.TicketNeedsPr(number=9, form=world.ticket_form("v")),
]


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
                    {"number": 9, "state": "open", "title": "v", **HIGH},
                    {"number": 10, "state": "open", "pull_request": {}},
                ]
            ]
        )
        found = tickets.ticket_states(text, "o/r", [world.state()])
        assert_that(found, equal_to(WANTED))

    def test_unparseable_pull_holds_tickets_back(self) -> None:
        """Unparseable pull holds tickets back."""
        text = json.dumps(
            [[{"number": 9, "state": "open", "title": "v", "labels": HIGH_LABEL}]]
        )
        found = tickets.ticket_states(text, "o/r", [world.state(draft=1)])
        assert_that(
            world.why(found[0]), equal_to((s.Source.PULL, "fixes"))  # noqa: SLD801
        )  # noqa: SLD801

    def test_ticket_state_unknown(self) -> None:
        """Ticket state unknown."""
        text = json.dumps([[{"number": 9, "state": "weird"}]])
        found = tickets.ticket_states(text, "o/r", [])
        assert_that(
            world.why(found[0]), equal_to((s.Source.ISSUE, "state"))  # noqa: SLD801
        )  # noqa: SLD801

    def test_ticket_without_number(self) -> None:
        """Ticket without number."""
        found = tickets.ticket_states(
            json.dumps([[{"state": "open"}]]), "o/r", []  # noqa: SLD801
        )  # noqa: SLD801
        assert isinstance(found[0], s.Unparseable)
        assert_that(found[0].number, equal_to(0))

    def test_tickets_not_json(self) -> None:
        """Tickets not json."""
        assert_that(
            world.why(tickets.ticket_states("x", "o/r", [])[0]),
            equal_to((s.Source.ISSUE, "json")),  # noqa: SLD801
        )

    def test_issue(self) -> None:
        """Issue."""
        text = json.dumps(
            [{"number": 9, "state": "open", "title": None, "labels": NORMAL_LABEL}]
        )
        found = tickets.issue(text, "o/r", 9, [])
        assert_that(
            found,
            equal_to(  # noqa: SLD801
                s.TicketNeedsPr(number=9, form=world.ticket_form("", s.Priority.NORMAL))
            ),
        )

    def test_issue_unreadable(self) -> None:
        """Issue unreadable."""
        assert_that(
            world.why(tickets.issue("[]", "o/r", 9, [])),
            equal_to((s.Source.ISSUE, "object")),  # noqa: SLD801
        )

    def test_head_of(self) -> None:
        """Head of."""
        assert_that(parse.head_of(world.pull()), equal_to(world.HEAD))
        assert_that(parse.head_of("[]"), equal_to(""))

    def test_refs_of(self) -> None:
        """Refs of."""
        ref = s.Ref(repo="o/r", number=7)  # noqa: SLD801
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

    def test_empty_pull(self) -> None:  # noqa: SLD801
        """Empty pull."""
        found = parse.pull(
            parse.Texts(pull="[]", comments="[]", checks="[]", files="[]"), "o/r", 3
        )
        assert_that(  # noqa: SLD801
            world.why(found), equal_to((s.Source.PULL, "object"))  # noqa: SLD801
        )  # noqa: SLD801
