"""A repository declared as one PR in flight starts no PR while one is open (#722).

bats-lang/bats had 20 or more open PRs, each carrying a regenerated bootstrap/c, so
one merge conflicted all the others, while ``next`` still said ``PR_CREATE`` for its
tickets with no PR. The owner's ruling: for a repository marked one PR in flight, a
fresh ticket is not ready while a PR is open.
"""

import json
import unittest
from collections.abc import Mapping

from hamcrest import assert_that, contains_string, equal_to

from pitboss import cli

from .cliworld import fake, run_next

DECLARED = json.dumps([[{"name": name} for name in ("p1", "one-pr-in-flight")]])
NONE_OPEN = json.dumps([[]])
REFUSED = "gh: repos/o/r/labels?per_page=100: Not Found (HTTP 404)"


def said(table: Mapping[str, str]) -> str:
    """Run ``next`` over ``o/r`` with these answers beside the fake's own.

    Args:
        table: the answers that replace the fake's, by path.

    Returns:
        What it printed.
    """
    return run_next(cli.main, fake(runs=table))[1]


class TestInFlight(unittest.TestCase):
    """Ticket 8 has no PR; PR 3 is open and fixes ticket 7."""

    def test_a_declared_repository_with_a_pr_open_creates_none(self) -> None:
        """Ticket 8 waits for the PR in flight instead of opening another."""
        out = said({"labels": DECLARED})
        assert_that("PR_CREATE" in out, equal_to(False))
        assert_that(
            out, contains_string("WAIT: ticket #8: cannot be worked on until o/r#3")
        )

    def test_a_declared_repository_with_no_pr_open_creates_one(self) -> None:
        """With nothing in flight, both tickets are ready."""
        out = said({"labels": DECLARED, "pulls?state=open": NONE_OPEN})
        for number in (7, 8):
            assert_that(out, contains_string(f"PR_CREATE: ticket #{number}: "))

    def test_a_repository_not_declared_creates_beside_an_open_pr(self) -> None:
        """Without the declaration, ticket 8 is ready as before."""
        assert_that(said({}), contains_string("PR_CREATE: ticket #8: "))

    def test_a_repository_not_declared_with_no_pr_open_creates_one(self) -> None:
        """Without the declaration and with nothing open, ticket 8 is ready."""
        out = said({"pulls?state=open": NONE_OPEN})
        assert_that(out, contains_string("PR_CREATE: ticket #8: "))

    def test_labels_that_are_no_json_blame_only_the_ticket_needing_a_pr(self) -> None:
        """Ticket 8 says the labels are unreadable; ticket 7, worked by PR 3, waits."""
        out = said({"labels": "x"})
        assert_that(
            out, contains_string("FILE_BUG: #8: fix the parsing issue: LABELS field")
        )
        assert_that(out, contains_string("WAIT: ticket #7: wait for PR #3"))
        assert_that(
            ("ISSUE field" in out, "PR_CREATE" in out), equal_to((False, False))
        )

    def test_labels_gh_refused_blame_only_the_ticket_needing_a_pr(self) -> None:
        """A 404 of the labels is a refused read of them, said by ticket 8 alone."""
        out = said({"labels": REFUSED})
        assert_that(
            out,
            contains_string(
                "READ_REFUSED: #8: gh refused to read repos/o/r/labels?per_page=100"
            ),
        )
        assert_that(out, contains_string("WAIT: ticket #7: wait for PR #3"))
        assert_that("PR_CREATE" in out, equal_to(False))
