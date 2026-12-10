"""``review-form`` prints the plan check a plan-checker posts (pitboss#641).

bats-lang/bats#736 at 529c383 (no plan check yet) and at 31e58b7 (refused, the Plan
rewritten): ``review-form`` answered ``PLAN_UNCHECKED -> PLAN_CHECK: Refused(...,
why='no review is due')`` and printed nothing, because the command ran its form for
the verbs REVIEW and REVIEW_PLAN only. The PR here is quire#1157 as GitHub answered
it on 2026-12-01 (``real.py``), taken out of draft, with no plan check and with a
refused one; each tag the machine gives the verb PLAN_CHECK is a case.
"""

import contextlib
import dataclasses
import io
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, equal_to

from pitboss import cli, machine, ready
from pitboss.kinds import Action as Verb
from pitboss.kinds import Tag

from .cliworld import run
from .readyworld import OPEN, PLAN, QUIRE_1157, Case, answers, plan_check

UNCHECKED = dataclasses.replace(OPEN, comments=())


def checked(word: str) -> Case:
    """The PR with one plan check of its Plan.

    Args:
        word: what the check says.

    Returns:
        The case.
    """
    return dataclasses.replace(UNCHECKED, comments=(plan_check(word, PLAN),))


CASES = {Tag.PLAN_UNCHECKED: UNCHECKED, Tag.PLAN_REFUSED: checked("refused")}
REVIEW = (
    *("--plan", "approved", "--execution", "approved", "--text", "fine"),
    *("--overlap-check", "none", "--quarantine-check", "none", "--race-check", "none"),
)
FORM = f"Plan check\nPlan check: ok\nPlan-digest: {PLAN}\n\nthe Plan holds"


def command(name: str, case: Case, *flags: str) -> tuple[int, str]:
    """Run a command on quire#1157 in a case.

    Args:
        name: the command.
        case: the PR and its comments.
        *flags: what the caller gives.

    Returns:
        The exit status and what it printed.
    """
    return run(cli.main, name, *QUIRE_1157, *flags, call=answers(case))


def printed(case: Case) -> tuple[int, Sequence[str]]:
    """Run ``review-form`` with a passing verdict.

    Args:
        case: the PR and its comments.

    Returns:
        The exit status and each comment printed.
    """
    code, out = command(
        "review-form", case, "--verdict", "ok", "--text", "the Plan holds"
    )
    return code, [c.strip("\n") for c in out.split(ready.END) if c.strip()]


class TestPlanCheckForm(unittest.TestCase):
    """Each state whose verb is PLAN_CHECK gets the form, with the flow's digest."""

    def test_the_cases_are_every_plan_checking_tag(self) -> None:
        """The cases are the tags the machine gives PLAN_CHECK, no more, no less."""
        tags = {t for t, rule in machine.RULES.items() if rule.do is Verb.PLAN_CHECK}
        assert_that(tags, equal_to(set(CASES)))

    def test_each_state_reads_as_its_tag(self) -> None:
        """``check-ready`` reads each case as its tag."""
        for tag, case in CASES.items():
            with self.subTest(tag=tag.name):
                _, out = command("check-ready", case)
                assert_that(out.split()[1], equal_to(tag.name))

    def test_the_form_is_printed(self) -> None:
        """The plan check, with the digest of the head's Plan, exit 0."""
        for tag, case in CASES.items():
            with self.subTest(tag=tag.name):
                assert_that(printed(case), equal_to((0, [FORM])))

    def test_the_printed_check_is_read_back(self) -> None:
        """Posted, the printed check passes the Plan: the PR is UNREVIEWED."""
        for tag, case in CASES.items():
            with self.subTest(tag=tag.name):
                _, comments = printed(case)
                posted = dataclasses.replace(case, comments=(*case.comments, *comments))
                _, out = command("check-ready", posted)
                assert_that(out.split()[1], equal_to(Tag.UNREVIEWED.name))

    def test_no_form_is_due_after_the_review(self) -> None:
        """Checked and reviewed: no form is due, and the command says so."""
        passed = checked("ok")
        _, review = command("review-form", passed, *REVIEW)
        reviewed = dataclasses.replace(
            passed, comments=(*passed.comments, review.split(ready.END)[0])
        )
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            found = command("review-form", reviewed, "--verdict", "ok", "--text", "x")
        assert_that(found, equal_to((1, "")))
        assert_that(
            said.getvalue().endswith("why='no review is due')\n"), equal_to(True)
        )
