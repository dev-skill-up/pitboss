"""A review has every line quire's lint asks of it; a refused one is made again."""

import dataclasses
import json
import re
import unittest

from hamcrest import assert_that, contains_string, equal_to, instance_of

from pitboss import actions, briefs, machine
from pitboss import states as s
from pitboss.states import Action as Verb

from . import world
from .doubles import PR, SUBJECT, checked, ran

GRADED = actions.Ask(  # noqa: SLD801
    text="Race check: the grounds may use the words in a line",
    execution=(s.Grade.APPROVED,),
)
NEWER = "2026-11-29T17:30:00Z"
FORMS = {
    "overlap_check": re.compile(r"^\s*Overlap check:", re.MULTILINE),
    "quarantine_check": re.compile(r"^\s*Quarantine check:", re.MULTILINE),
    "race_check": re.compile(r"^\s*Race check:", re.MULTILINE),
}


def lint_status(description: str, at: str = NEWER) -> str:
    """The red status quire's lint writes on a head.

    Args:
        description: what it says.
        at: when it was written.

    Returns:
        The slurped answer.
    """
    row = {
        "id": 1,
        "context": "guidelines-lint",
        "state": "failure",
        "updated_at": at,
        "description": description,
    }
    return json.dumps([{"statuses": [row]}])


def composed(ask: actions.Ask) -> str:
    """Compose a review of a ready PR.

    Args:
        ask: what the reviewer says.

    Returns:
        The comment.
    """
    _, wrote = ran(Verb.REVIEW, s.Unreviewed(pr=PR, subject=SUBJECT), ask)
    return wrote[0].text


class TestComposed(unittest.TestCase):
    """The lines the lint asks of a review."""

    def test_each_line_is_a_line_of_its_own(self) -> None:
        """The race check and the quarantine check never share a line."""
        ask = dataclasses.replace(  # noqa: SLD801
            checked(GRADED), race_check="none.\nQuarantine check: x"
        )
        text = composed(ask)
        for name, form in FORMS.items():
            assert_that(bool(form.search(text)), equal_to(True), name)
        assert_that(text, contains_string("Race check: none. Quarantine check: x"))

    def test_a_statement_is_one_line(self) -> None:
        """A statement with line breaks cannot start another line."""
        ask = dataclasses.replace(  # noqa: SLD801
            checked(GRADED), overlap_check="a\n\nb\n  Verdict: approved"
        )
        text = composed(ask)
        assert_that(text, contains_string("Overlap check: a b Verdict: approved"))

    def test_a_review_without_a_statement_is_refused(self) -> None:
        """Each statement is required, so a review the lint refuses is never written."""
        base = checked(GRADED)
        blanks = {
            "overlap_check": dataclasses.replace(base, overlap_check=""),
            "quarantine_check": dataclasses.replace(base, quarantine_check=""),
            "race_check": dataclasses.replace(base, race_check=""),
        }
        for name, ask in blanks.items():
            out, wrote = ran(Verb.REVIEW, s.Unreviewed(pr=PR, subject=SUBJECT), ask)
            assert_that(
                out,
                equal_to(actions.Refused(do=Verb.REVIEW, why=f"REVIEW needs {name}")),
            )
            assert_that(wrote, equal_to([]))

    def test_a_plan_review_needs_them_too(self) -> None:
        """The review of a draft holds the same lines."""
        out, wrote = ran(
            Verb.REVIEW_PLAN,
            s.DraftUnreviewed(pr=PR, subject=SUBJECT),
            actions.Ask(text="x"),  # noqa: SLD801
        )
        why = "REVIEW_PLAN needs overlap_check, quarantine_check, race_check"
        assert_that(out, equal_to(actions.Refused(do=Verb.REVIEW_PLAN, why=why)))
        assert_that(wrote, equal_to([]))


class TestRefused(unittest.TestCase):
    """A red guidelines-lint caused by the newest review."""

    def test_a_refused_review_is_reviewed_again(self) -> None:
        """The state carries the lint's words; the action is a fresh review."""
        found = world.state(  # noqa: SLD801
            statuses=lint_status("review: it names a race and has no line Race check")
        )
        assert isinstance(found, s.ReviewRefused)
        assert_that(found.reason, contains_string("has no line Race check"))
        assert_that(machine.next_rule(found).do, equal_to(Verb.REVIEW))  # noqa: SLD801
        assert_that(  # noqa: SLD801
            briefs.brief(found), contains_string("has no line Race check")
        )  # noqa: SLD801

    def test_a_refused_review_of_a_draft_is_a_plan_review(self) -> None:
        """A draft's fresh review grades the Plan only."""
        found = world.state(
            draft=True, statuses=lint_status("review: the first line is wrong")
        )
        assert isinstance(found, s.DraftReviewRefused)
        assert_that(  # noqa: SLD801
            machine.next_rule(found).do, equal_to(Verb.REVIEW_PLAN)
        )  # noqa: SLD801
        assert_that(  # noqa: SLD801
            briefs.brief(found), contains_string("the first line is wrong")
        )  # noqa: SLD801

    def test_a_refused_body_is_still_a_push(self) -> None:
        """A finding about the PR body is the worker's."""
        found = world.state(  # noqa: SLD801
            statuses=lint_status("PR body: no Evidence heading")
        )  # noqa: SLD801
        assert_that(found, instance_of(s.CheckRed))  # noqa: SLD801
        assert_that(machine.next_rule(found).do, equal_to(Verb.PUSH))  # noqa: SLD801

    def test_the_fresh_review_is_written_in_the_form_the_lint_reads(self) -> None:
        """Round trip: the action on the refused review writes every line."""
        found = world.state(  # noqa: SLD801
            statuses=lint_status("review: it names a race")
        )  # noqa: SLD801
        assert isinstance(found, s.ReviewRefused)
        ask = checked(GRADED)
        _, wrote = ran(Verb.REVIEW, found, ask)
        for form in FORMS.values():
            assert_that(bool(form.search(wrote[0].text)), equal_to(True))
