"""``review-form``: the review a reviewer posts, printed by pitboss (pitboss#588).

The PR is real (quire#1157 as GitHub answered it on 2026-12-01, ``real.py``),
plan-checked and taken out of draft where a case says so. What the command prints
is posted back as the PR's next comments, and ``check-ready`` reads them.
"""

import dataclasses
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, empty, equal_to

from pitboss import cli, digests, ready

from .cliworld import run
from .readyworld import Case, answers, plan_check
from .real import pull_field, read_answers

QUIRE_PULL = read_answers("bats-lang/quire", 1157)
QUIRE_1157 = ("bats-lang/quire", "1157")
PLAN = digests.plan_digests(str(pull_field(QUIRE_PULL, "body")))[0]
CHECKED = Case(pr=QUIRE_PULL, comments=(plan_check("ok", PLAN),))
OPEN = dataclasses.replace(CHECKED, pull={"draft": False})
CHECKS = (
    "--overlap-check",
    "no published signature changes",
    "--quarantine-check",
    "no test is quarantined",
    "--race-check",
    "no shared state",
    "--text",
    "grounds",
)
APPROVE = ("--execution", "approved", *CHECKS)


def ready_of(case: Case) -> tuple[int, str]:
    """Run ``check-ready`` on a case, as the repository's job does.

    Args:
        case: the PR and its changes.

    Returns:
        The exit status and the state it printed.
    """
    code, out = run(
        cli.main, "check-ready", "bats-lang/quire", "1157", call=answers(case)
    )
    return code, out.split()[1]


def printed(case: Case, *flags: str) -> tuple[int, Sequence[str]]:
    """Run ``review-form`` on a case.

    Args:
        case: the PR and its changes.
        *flags: the grades, checks and grounds.

    Returns:
        The exit status and each comment printed.
    """
    code, out = run(cli.main, "review-form", *QUIRE_1157, *flags, call=answers(case))
    return code, [c.strip("\n") for c in out.split(ready.END) if c.strip()]


def posted(case: Case, comments: Sequence[str]) -> Case:
    """Add the printed comments after a case's own.

    Args:
        case: the PR and its changes.
        comments: what ``review-form`` printed.

    Returns:
        The case with them posted.
    """
    return dataclasses.replace(case, comments=(*case.comments, *comments))


class TestReviewForm(unittest.TestCase):
    """What ``review-form`` prints, read back by ``check-ready``."""

    def test_approval_is_read_as_a_review(self) -> None:
        """A plan check and the printed approval of the head: check-ready is green."""
        code, comments = printed(OPEN, *APPROVE)
        assert_that((code, len(comments)), equal_to((0, 1)))
        assert_that(comments[0], equal_to(comments[0].strip()))
        assert_that(ready_of(posted(OPEN, comments)), equal_to((0, "CHECKS_PENDING")))

    def test_form_lines(self) -> None:
        """The comment has the lines the parser reads, with the PR's digests."""
        _, [comment] = printed(OPEN, *APPROVE)
        words = [line.split(":")[0] for line in comment.splitlines()[1:6]]
        assert_that(
            words, equal_to(["Plan", "Execution", "Verdict", "Body", "Plan-digest"])
        )

    def test_changes_needed_is_read_as_a_rejection(self) -> None:
        """The printed review asking for changes: check-ready is red, rejected."""
        _, comments = printed(OPEN, "--execution", "changes-needed", *CHECKS)
        assert_that(ready_of(posted(OPEN, comments)), equal_to((1, "REJECTED")))

    def test_draft_gets_a_plan_review(self) -> None:
        """A draft's Plan review grades no Execution; the draft is approved."""
        code, comments = printed(CHECKED, *CHECKS)
        assert_that(code, equal_to(0))
        assert_that(
            ready_of(posted(CHECKED, comments)), equal_to((1, "DRAFT_APPROVED"))
        )

    def test_no_review_due(self) -> None:
        """No plan check yet: the machine names no review, so nothing is printed."""
        unchecked = dataclasses.replace(OPEN, comments=())
        assert_that(printed(unchecked, *APPROVE), equal_to((1, [])))

    def test_missing_checks(self) -> None:
        """A review without its grades and checks is refused, and nothing printed."""
        code, comments = printed(OPEN)
        assert_that(code, equal_to(1))
        assert_that(comments, empty())
