"""More of the parser's tests: bad inputs, lists and digests."""

import json
import unittest

from hamcrest import assert_that, equal_to, is_

import pitboss.pull_numbers as pull_numbers
from pitboss import bad, digests, parse, pulls, reading, tickets
import pitboss.handles as handles
from pitboss.kinds import Tag
from pitboss.trust import Commented
import pitboss.ticket_states as ticket_states
import pitboss.kinds as kinds
from pitboss import ticketed

from . import shapes, world
from .doubles import REF

WEIRD_RUN = ("ci", "completed", "weird")


WEIRD_RUN = ("ci", "completed", "weird")


class TestUnparseableInput(unittest.TestCase):
    """Unparseable."""

    def test_pull_fields(self) -> None:
        """Each field of a pull the parser cannot read is named."""
        shapes.sweep_state(
            self,
            [
                (shapes.PULL, "number", {"number": None}),
                (shapes.PULL, "number", {"number": True}),
                (shapes.PULL, "head", {"head": None}),
                (shapes.PULL, "draft", {"draft": "yes"}),
                (shapes.PULL, "mergeable_state", {"mergeable_state": "weird"}),
                (shapes.PULL, "body", {"body": 5}),
                (shapes.PULL, "labels", {"labels": 5}),
                (shapes.CHECKS, "status", {"run": [("ci", "weird", None)]}),
                (shapes.CHECKS, "conclusion", {"run": [WEIRD_RUN]}),
            ],
        )

    def test_texts(self) -> None:
        """Each text that is not what it should be is named."""
        shapes.stated(Tag.CHECKS_PENDING, run=[])
        alien = world.comments("x", who="ALIEN")
        shapes.sweep_texts(
            self,
            [
                (shapes.PULL, "json", {"pull": "x"}),
                (shapes.CHECKS, "check_runs", {"checks": '[{"check_runs": 1}]'}),
                (shapes.FILES, "filename", {"files": '[[{"x": 1}]]'}),
                (shapes.COMMENTS, "author_association", {"comments": alien}),
            ],
        )

    def test_numbers(self) -> None:
        """A list of open numbers that is not one is named."""
        shapes.sweep_numbers(self, [("pages", "{}"), ("page", "[1]")])


class TestRefusals(unittest.TestCase):
    """Unparseable."""

    def test_unknown_grades(self) -> None:
        """A grade the parser does not know is named."""
        header = f"Independent review (x) of head {world.HEAD}: perhaps"
        shapes.sweep_thread(
            self,
            [
                ("Plan", [{"plan": "maybe"}]),
                ("Verdict", [{"execution": "fine"}]),
                ("grade", [header]),
                ("head", ["Independent review of nothing"]),
                ("Plan-digest", [{"digest": "XYZ"}]),
            ],
        )

    def test_rulings_and_plan_checks(self) -> None:
        """A ruling or a plan check with no usable line is named."""
        shapes.sweep_thread(
            self,
            [
                ("Ruling", ["Opus ruling"]),
                ("Ruling", ["Opus ruling\nRuling: shrug"]),
                ("Plan check", ["Plan check\nPlan check:"]),
                ("Plan check", ["Plan check\nPlan check: maybe"]),
            ],
        )

    def test_value_is_cut_short(self) -> None:
        """Value is cut short."""
        found = shapes.built(mergeable_state="w" * 500)
        assert isinstance(found, kinds.Unparseable)
        assert_that(len(found.value) <= 80, is_(True))

    def test_decode_says_bad(self) -> None:
        """Decode says bad."""
        with self.assertRaises(bad.Bad):
            reading.decode(kinds.Source.PULL, "x")


HIGH_LABEL = [{"name": "p1"}]
HIGH = {"labels": HIGH_LABEL}
NORMAL_LABEL = [{"name": "p2"}]
WANTED = [
    ticket_states.TicketHasPr(number=7, pull=3),
    ticket_states.TicketClosed(number=8),
    ticket_states.TicketNeedsPr(number=9, form=world.ticket_form("v")),
]


class TestLists(unittest.TestCase):
    """Lists."""

    def test_numbers(self) -> None:
        """Numbers."""
        text = json.dumps([[{"number": 1}, {"number": 2}]])
        assert_that(pull_numbers.pull_numbers(text), equal_to([1, 2]))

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
        found = tickets.ticket_states(text, "o/r", [shapes.built()])
        assert_that(found, equal_to(WANTED))

    def test_ticket_refusals(self) -> None:
        """A ticket that cannot be read is named."""
        held = json.dumps([[{"number": 9, "state": "open", "labels": HIGH_LABEL}]])
        weird = json.dumps([[{"number": 9, "state": "weird"}]])
        shapes.sweep_tickets(
            self,
            [
                (shapes.PULL, "fixes", held, [{"draft": 1}]),
                (shapes.ISSUE, "state", weird, []),
                (shapes.ISSUE, "json", "x", []),
            ],
        )

    def test_issue_unreadable(self) -> None:
        """An issue that is not an object is named."""
        shapes.refused(
            tickets.issue("[]", handles.Ref(repo="o/r", number=9), []),
            shapes.ISSUE,
            "object",
        )

    def test_ticket_without_number(self) -> None:
        """Ticket without number."""
        [first] = tickets.ticket_states('[[{"state": "open"}]]', "o/r", [])
        assert isinstance(first, kinds.Unparseable)
        assert_that(first.number, equal_to(0))

    def test_issue(self) -> None:
        """Issue."""
        text = json.dumps(
            [{"number": 9, "state": "open", "title": None, "labels": NORMAL_LABEL}]
        )
        form = world.ticket_form(title="", priority=ticketed.Priority.NORMAL)
        asked = handles.Ref(repo="o/r", number=9)
        wanted = ticket_states.TicketNeedsPr(number=9, form=form)
        assert_that(tickets.issue(text, asked, []), equal_to(wanted))

    def test_head_of(self) -> None:
        """Head of."""
        assert_that(pulls.head_of(world.pull()), equal_to(world.HEAD))
        assert_that(pulls.head_of("[]"), equal_to(""))

    def test_refs_of(self) -> None:
        """Refs of."""
        assert_that(pulls.refs_of(world.pull(), "o/r"), equal_to([REF]))
        assert_that(pulls.refs_of("[]", "o/r"), equal_to([]))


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
            parse.Texts(
                pull="[]", commented=Commented(comments="[]"), checks="[]", files="[]"
            ),
            "o/r",
            3,
        )
        assert_that(world.why(found), equal_to((kinds.Source.PULL, "object")))
