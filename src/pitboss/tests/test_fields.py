"""A blocker is a field: a line or a sentence that opens with a wording (pitboss#597).

A wording inside a sentence, after a colon or a semicolon, in a code block or a
code span, in a table row or a quote, or in a clause that takes its item back
("is not needed unless") is ordinary text. Each case is the real text of a row
of pitboss#597: #598, #606, #609 and #648 (pitboss#647's body).
"""

import contextlib
import dataclasses
import io
import json
import unittest

from hamcrest import assert_that, contains_string, equal_to

from pitboss import blocking, cli
from pitboss.kinds import Tag

from .cliworld import run
from .every_state import every
from .printed_lines import printed
from .readyworld import Case, answers
from .real import PullAnswers, pull_field, read_answers

# pitboss#584 as GitHub answered it: no plan check, so PLAN_UNCHECKED.
PITBOSS_PULL = read_answers("dev-skill-up/pitboss", 584)
BODY = str(pull_field(PITBOSS_PULL, "body"))
QUIRE = "bats-lang/quire"
# pitboss#647's Plan line and Evidence block, as they were when check-ready gave
# FILE_BUG at dd4728ee (pitboss#648).
QUOTED_BRIEF = (
    "It asserts `WAIT: PR #3: in the merge queue or bound for it; wait for the "
    "queue` and no `ENQUEUE`. `TestQuire1367` parses quire#1367 as GitHub "
    "answered it at 08:50Z while it was in the queue, and finds QUEUED.\n"
)
QUOTED_OUTPUT = (
    "```\n$ pitboss next --repo bats-lang/quire | grep 1367\n"
    "p1 bats-lang/quire ENQUEUE: PR #1367: enable auto-merge (merge queue) for "
    "bats-lang/quire#1367 at head 5452e2968c2d85ee4aca75b3b54bf7025957c942\n"
    "p1 bats-lang/quire WAIT: ticket #1353: wait for PR #1367\n```\n"
)
# quire#1268's Plan table before its row was reworded (pitboss#606).
TABLE = (
    "| Piece | Status |\n|---|---|\n"
    "| scripts/sync-clients.sh in bats (tools/sync-clients, bats test) | done here |\n"
    "| scripts/sync-providers.py in bats | #1279, split from #923: blocked on an "
    "HTTPS client and a loopback server package (repository-prototype#543, #740; "
    "bats#667) |\n"
)
# quire#1278's line before it was corrected (pitboss#609).
NOT_NEEDED = (
    "Blocked on: bats-lang/repository-prototype#879 is not needed unless the file "
    "is a pin-audit template (check canonical-files first); if it is, an rp "
    "template pull request comes first."
)
# repository-prototype#845's sentence (pitboss#598).
HOLDS_A_FILE = (
    "Quire check.yml is held by templates (#651), so the fix is a template: "
    "quire#1243 form."
)


# Fields whose clause says more of the item after its first comma, colon or
# parenthesis; the more is no taking back (the review of pitboss#649).
STILL_FIELDS = {
    "Depends on quire#1178: a book's rule for `math` is not kept today (the css "
    "package keeps a rule only for the book's own elements, and a math element is "
    "not one), so the test cannot pass before it.": ("bats-lang/quire", 1178),
    "Piece of bats-lang/quire#608. Dependency: quire#846 merged (same file, avoids "
    "conflicts). text_tables' entries are tested, not proved, against the WHATWG "
    "index; say so in the PR.": ("bats-lang/quire", 846),
    "Blocked on bats-lang/bats#5, which is not yet merged.": ("bats-lang/bats", 5),
    # pwa#223: an adverb between the subject and the wording.
    "This ticket also cannot be worked on until bats-lang/bats#592 is merged: "
    "`bats merge-proof` proof 4 runs `scripts/bootstrap-c.sh`, which this "
    "repository does not have.": ("bats-lang/bats", 592),
    "This ticket is still not started until bats-lang/bats#7 has merged.": (
        "bats-lang/bats",
        7,
    ),
}
TAKEN_BACK = [
    NOT_NEEDED,
    "Blocked on bats-lang/bats#5 if it is reopened.",
]


def checked_line(case: Case) -> str:
    """Run ``check-ready`` on a case.

    Args:
        case: the PR and its changes.

    Returns:
        The line it printed.
    """
    argv = ("check-ready", case.pr.repo, str(case.pr.number))
    with contextlib.redirect_stderr(io.StringIO()):
        _, out = run(cli.main, *argv, call=answers(case))
    return out


def ready(case: Case) -> str:
    """Run ``check-ready`` on a case.

    Args:
        case: the PR and its changes.

    Returns:
        The state it printed.
    """
    return checked_line(case).split(": ", 1)[1].split(" ->")[0]


def with_body(added: str) -> Case:
    """pitboss#584 with text added to the end of its body.

    Args:
        added: the text.

    Returns:
        The case.
    """
    return Case(pr=PITBOSS_PULL, pull={"body": f"{BODY}\n\n{added}"})


def open_issue(number: int, body: str) -> str:
    """An open ticket, as GitHub answers it.

    Args:
        number: the ticket.
        body: its text.

    Returns:
        The answer.
    """
    row = {"number": number, "state": "open", "title": "T", "body": body}
    return json.dumps([row])


def with_ticket(body: str) -> Case:
    """pitboss#584 whose ticket #583 is open with a body, rp#879 open too.

    Args:
        body: the ticket's text.

    Returns:
        The case.
    """
    tickets = {583: open_issue(583, body), 879: open_issue(879, "x")}
    pr: PullAnswers = dataclasses.replace(PITBOSS_PULL, tickets=tickets)
    return Case(pr=pr)


class TestQuoted(unittest.TestCase):
    """Quoted output and prose name no blocker (pitboss#648)."""

    def test_as_it_is(self) -> None:
        """pitboss#584 as it is: the plan check is next."""
        assert_that(ready(Case(pr=PITBOSS_PULL)), equal_to("PLAN_UNCHECKED"))

    def test_a_quoted_wait_in_a_code_block(self) -> None:
        """pitboss's own output in a fenced block is no wait on #1367."""
        assert_that(ready(with_body(QUOTED_OUTPUT)), equal_to("PLAN_UNCHECKED"))

    def test_a_brief_in_a_code_span(self) -> None:
        """``; wait for`` in a span, then a number on the line, is no wait."""
        assert_that(ready(with_body(QUOTED_BRIEF)), equal_to("PLAN_UNCHECKED"))

    def test_every_tag_has_a_state(self) -> None:
        """The lines below are of every tag's state."""
        assert_that({t for t, _ in every()}, equal_to(set(Tag)))

    def test_no_printed_line_is_a_field(self) -> None:
        """No line pitboss prints for a state names a blocker or a condition."""
        for line in printed():
            with self.subTest(line):
                assert_that(blocking.stated(line, "o/r"), equal_to([]))
                assert_that(blocking.conditions(line), equal_to([]))


class TestNotAField(unittest.TestCase):
    """A wording that is no field of the item's own blockers."""

    def test_a_table_row_about_another_ticket(self) -> None:
        """The row's blockers are #1279's: the state is the one without it."""
        assert_that(ready(with_body(TABLE)), equal_to("PLAN_UNCHECKED"))

    def test_a_blocker_taken_back(self) -> None:
        """A Fixes ticket's 'Blocked on: X is not needed unless', X open: no wait."""
        assert_that(ready(with_ticket(NOT_NEEDED)), equal_to("PLAN_UNCHECKED"))

    def test_the_ticket_blocked_on_the_same_item(self) -> None:
        """The control: the same ticket blocked on X, X open, waits on X.

        It waited past the time it may, so ``act`` and ``check-ready`` say it so.
        """
        said = "Blocked on: bats-lang/repository-prototype#879."
        assert_that(
            checked_line(with_ticket(said)),
            contains_string(
                "OVERDUE -> STALLED: PR #584: cannot be worked on until "
                "bats-lang/repository-prototype#879; it waited on ITEMS"
            ),
        )

    def test_what_holds_a_file(self) -> None:
        """'is held by' inside a sentence says what holds a file (pitboss#598)."""
        assert_that(
            blocking.stated(HOLDS_A_FILE, "bats-lang/repository-prototype"),
            equal_to([]),
        )

    def test_a_field_that_says_more(self) -> None:
        """A negation after the item's own words does not take the item back."""
        for text, (repo, number) in STILL_FIELDS.items():
            with self.subTest(text):
                found = [(r.repo, r.number) for r in blocking.stated(text, QUIRE)]
                assert_that(found, equal_to([(repo, number)]))

    def test_a_field_taken_back(self) -> None:
        """'is not needed unless' and a bare 'if' take the item back: no field."""
        for text in TAKEN_BACK:
            with self.subTest(text):
                assert_that(list(blocking.fields(text)), equal_to([]))
