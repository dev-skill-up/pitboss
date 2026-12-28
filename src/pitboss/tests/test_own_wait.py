"""A PR never waits on itself, however its ticket's text names it (pitboss#755).

PR 3 of o/r fixes ticket 7, which waits on o/x#5 and says why with PR 3's address.
"""

import json
import unittest

from hamcrest import assert_that, contains_string, equal_to

from pitboss import cli, handles, waiting
from pitboss.trust import Commented

from . import world
from .cliworld import fake, one_issue, run_next

NAMED = (
    "Depends on o/x#5, which r#3 needs.",
    "Depends on o/x#5 merging (r#3's check needs it).",
    "Depends on o/x#5: r#3 cites its run.",
    "Depends on o/x#5: O/R#3 cites its run.",
    "Depends on o/x#5 and r#3.",
)
WAITED_FOR = handles.ticket_ref("o/x", 5)
CLOSED = json.dumps([{"number": 5, "state": "closed", "title": "V"}])


def said(text: str, item: str) -> str:
    """Run ``next`` over o/r, where PR 3 is an open issue too, as GitHub has it.

    Args:
        text: what ticket 7 says.
        item: the answer for o/x#5.

    Returns:
        What it printed.
    """
    table = {
        "issues/7": one_issue(7, "T", text),
        "issues/5": item,
        "issues/3": one_issue(3, "P"),
    }
    return run_next(cli.main, fake(runs=table))[1]


class TestOwnWait(unittest.TestCase):
    """The PR's own address in the text of the ticket it fixes."""

    def test_wanted_has_the_real_item_alone(self) -> None:
        """What the PR waits for is the item, not the PR."""
        for text in NAMED:
            ticket = (handles.ticket_ref("o/r", 7), json.dumps([{"body": text}]))
            with self.subTest(text):
                found = waiting.wanted(
                    world.pull(), Commented(comments="[]"), [ticket], "o/r"
                )
                assert_that(found, equal_to([WAITED_FOR]))

    def test_next_says_the_real_item_alone(self) -> None:
        """While the item is open, ``next`` says the PR waits on it and no other."""
        for text in NAMED:
            with self.subTest(text):
                line = "PR #3: cannot be worked on until o/x#5\n"
                assert_that(said(text, one_issue(5, "V")), contains_string(line))

    def test_next_goes_on_once_the_real_item_is_closed(self) -> None:
        """With the item closed, the open PR no longer waits."""
        for text in NAMED:
            with self.subTest(text):
                assert_that(said(text, CLOSED), contains_string("MERGE: PR #3: "))
