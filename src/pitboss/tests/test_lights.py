"""A red status that says ``PR body:`` is a refused body, whatever its name (#773).

bats-lang/quire#1616 at head 63d7fc77, 2026-12-30T15:44:07Z: the commit status
``guidelines-lint`` was ``failure`` with the description in ``BODY``. It read as
CHECK_RED -> PUSH; an edit of the body and a comment cleared it, with no push.
"""

import unittest

from pitboss import kinds, machine
from pitboss import states as s
from pitboss.kinds import Action as Verb
from pitboss.kinds import Awaited, Tag, Wait

from . import patterns as pat

BODY = 'PR body: it names a race and has no line "Root cause: ..."'
EDIT = "the lint refused the PR body: edit it, then wait for the lint"
AT = "2026-12-30T15:44:07Z"
LATER = "2026-12-30T15:50:00Z"


def lit(
    name: str, description: str, light: str = "failure", **over: object
) -> s.PullState | kinds.Unparseable:
    """Parse a PR whose head has one commit status.

    Args:
        name: the status's context.
        description: what it says.
        light: its state.
        **over: fields of the PR to replace.

    Returns:
        The state.
    """
    row = pat.status_row(name, light, updated_at=AT, description=description)
    return pat.state(statuses=pat.slurp_statuses(row), **over)


class TestBodyRefusals(unittest.TestCase):
    """The description of a red status says whether the body was refused."""

    def test_guidelines_lint_body_refusal_is_body_refused(self) -> None:
        """quire#1616: the body is edited and the lint awaited, never a push."""
        found = lit("guidelines-lint", BODY)
        pat.typed(found, Tag.BODY_REFUSED)
        pat.same(getattr(found, "pending"), ["guidelines-lint"])
        pat.briefed(found, EDIT)
        do = machine.next_rule(found).do
        pat.same(isinstance(do, Wait) and do.on is Awaited.CHECK_RUN, True)

    def test_the_description_decides_whatever_the_name(self) -> None:
        """``text-lint`` reads as before, and so does a lint named nowhere here."""
        for name in ("text-lint", "another-lint"):
            with self.subTest(name=name):
                pat.typed(lit(name, BODY), Tag.BODY_REFUSED)

    def test_another_red_is_a_push_as_before(self) -> None:
        """A red that does not begin ``PR body:`` is a failed check."""
        for name in ("guidelines-lint", "text-lint", "another-lint"):
            for said in ("", "see the log", "the PR body: is short"):
                with self.subTest(name=name, said=said):
                    pat.moves(lit(name, said), Tag.CHECK_RED, Verb.PUSH)

    def test_a_refused_review_is_read_as_before(self) -> None:
        """``review:`` is the review's of ``guidelines-lint``, and no other's."""
        said = "review: it has no line Race check"
        pat.moves(lit("guidelines-lint", said), Tag.REVIEW_REFUSED, Verb.REVIEW)
        pat.moves(lit("text-lint", said), Tag.CHECK_RED, Verb.PUSH)

    def test_a_green_one_stays_green(self) -> None:
        """Only a red status refuses."""
        for name in ("guidelines-lint", "text-lint"):
            with self.subTest(name=name):
                pat.typed(lit(name, BODY, "success"), Tag.MERGEABLE)

    def test_a_refusal_older_than_the_checks_is_outdated_as_before(self) -> None:
        """A comment reruns ``guidelines-lint``; it does not rerun ``text-lint``."""
        run = {"id": 1, "name": "ci", "status": "completed", "conclusion": "success"}
        row = {**run, "check_suite": {"id": 1}, "completed_at": LATER}
        done = pat.slurp_rows("check_runs", row)
        stale = lit("guidelines-lint", BODY, checks=done)
        pat.moves(stale, Tag.OUTDATED, Verb.RERUN)
        pat.typed(lit("text-lint", BODY, checks=done), Tag.BODY_REFUSED)
