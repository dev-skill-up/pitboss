"""A review has every line quire's lint asks of it; a refused one is made again."""

import re
import unittest

from pitboss import actions, outcomes
from pitboss import states as s
from pitboss import kinds
from pitboss.kinds import Action as Verb, Tag

from .doubles import DRAFT_UNREVIEWED, UNREVIEWED, checked
from . import patterns as pat

GRADED = pat.approving("Race check: the grounds may use the words in a line")
NEWER = "2026-11-29T17:30:00Z"
FORMS = {
    "overlap_check": re.compile(r"^\s*Overlap check:", re.MULTILINE),
    "quarantine_check": re.compile(r"^\s*Quarantine check:", re.MULTILINE),
    "race_check": re.compile(r"^\s*Race check:", re.MULTILINE),
}


def lint_state(description: str, **over: object) -> s.PullState | kinds.Unparseable:
    """Parse a PR whose head has the red status quire's lint writes.

    Args:
        description: what the status says.
        **over: fields of the PR to replace.

    Returns:
        The state.
    """
    row = pat.status_row(
        "guidelines-lint",
        "failure",
        updated_at=NEWER,
        description=description,
    )
    return pat.state(statuses=pat.slurp_statuses(row), **over)


def review_text(**statements: str) -> str:
    """Compose the graded review of a ready PR.

    Args:
        **statements: what it says of each thing the lint asks of a review.

    Returns:
        The comment.
    """
    return pat.written(Verb.REVIEW, UNREVIEWED, checked(GRADED, **statements))


def read_as_forms(text: str) -> None:
    """Assert that a review has every line the lint asks of it.

    Args:
        text: the review.
    """
    for form in FORMS.values():
        pat.same(bool(form.search(text)), True)


class TestComposed(unittest.TestCase):
    """The lines the lint asks of a review."""

    def test_each_line_is_a_line_of_its_own(self) -> None:
        """The race check and the quarantine check never share a line."""
        text = review_text(race="none.\nQuarantine check: x")
        read_as_forms(text)
        pat.has(text, "Race check: none. Quarantine check: x")

    def test_a_statement_is_one_line(self) -> None:
        """A statement with line breaks cannot start another line."""
        text = review_text(overlap="a\n\nb\n  Verdict: approved")
        pat.has(text, "Overlap check: a b Verdict: approved")

    def test_a_review_without_a_statement_is_refused(self) -> None:
        """Each statement is required, so a review the lint refuses is never written."""
        blanks = {
            "overlap_check": checked(GRADED, overlap=""),
            "quarantine_check": checked(GRADED, quarantine=""),
            "race_check": checked(GRADED, race=""),
        }
        for name, ask in blanks.items():
            out, wrote = pat.ran(Verb.REVIEW, UNREVIEWED, ask)
            pat.same(out, outcomes.Refused(do=Verb.REVIEW, why=f"REVIEW needs {name}"))
            pat.same(wrote, [])

    def test_a_plan_review_needs_them_too(self) -> None:
        """The review of a draft holds the same lines."""
        out, wrote = pat.ran(Verb.REVIEW_PLAN, DRAFT_UNREVIEWED, actions.Ask(text="x"))
        why = "REVIEW_PLAN needs plan, overlap_check, quarantine_check, race_check"
        pat.same(out, outcomes.Refused(do=Verb.REVIEW_PLAN, why=why))
        pat.same(wrote, [])


def refused_review(description: str) -> s.Refused:
    """Parse a PR whose newest review the lint refused.

    Args:
        description: what the status says.

    Returns:
        The state.
    """
    found = lint_state(description)
    return pat.narrowed(found, s.Refused, Tag.REVIEW_REFUSED)


class TestRefused(unittest.TestCase):
    """A red guidelines-lint caused by the newest review."""

    def test_a_refused_review_is_reviewed_again(self) -> None:
        """The state carries the lint's words; the action is a fresh review."""
        found = refused_review("review: it names a race and has no line Race check")
        pat.has(found.reason, "has no line Race check")
        pat.next_is(found, Verb.REVIEW)
        pat.briefed(found, "has no line Race check")

    def test_a_refused_review_of_a_draft_is_a_plan_review(self) -> None:
        """A draft's fresh review grades the Plan only."""
        found = lint_state("review: the first line is wrong", draft=True)
        pat.moves(found, Tag.DRAFT_REVIEW_REFUSED, Verb.REVIEW_PLAN)
        pat.briefed(found, "the first line is wrong")

    def test_a_refused_body_is_still_a_push(self) -> None:
        """A finding about the PR body is the worker's."""
        pat.moves(lint_state("PR body: no Evidence heading"), Tag.CHECK_RED, Verb.PUSH)

    def test_the_fresh_review_is_written_in_the_form_the_lint_reads(self) -> None:
        """Round trip: the action on the refused review writes every line."""
        found = refused_review("review: it names a race")
        read_as_forms(pat.written(Verb.REVIEW, found, checked(GRADED)))
