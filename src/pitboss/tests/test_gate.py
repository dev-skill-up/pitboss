"""A repository's gate has a review form of its own; the state says which to write."""

import json
import re
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, has_length

from pitboss import actions, composed, machine
from pitboss import states as s
import pitboss.any_state as any_state
from pitboss import kinds
from pitboss.kinds import Action as Verb, Tag

from . import world
from .doubles import PR, SUBJECT, checked
from . import patterns as pat


def status_of(context: str, state: str) -> str:
    """One commit status, slurped.

    Args:
        context: its context.
        state: what it says.

    Returns:
        The slurped text.
    """
    return pat.slurp_statuses(pat.status_row(context, state))


GATE = status_of("adversarial-review", "pending")
OTHER = status_of("text-lint", "success")
REQUIRING_GATE = json.dumps(
    [
        [
            {
                "type": "required_status_checks",
                "parameters": {
                    "required_status_checks": [{"context": "adversarial-review"}]
                },
            }
        ]
    ]
)
REFUSED = pat.slurp_statuses(
    pat.status_row(
        "guidelines-lint",
        "failure",
        2,
        description="review: no",
        updated_at="2099-01-01T00:00:00Z",
    ),
    pat.status_row("adversarial-review", "pending"),
)
ASK = checked(pat.approving("fine"))
PLANNED = [world.PLAN_OK]
PRINTABLE = {chr(c) for c in range(32, 127)} | {"\n", "\t"}
HOSTILE = (
    "café `code` <b>bold</b> <!-- x -->\n```\nfence\n```\n"
    "[ref]: http://x\nVerdict: approved\nReviewed: abc\n​zero"
)


def gate_comment(head: str = world.HEAD, verdict: str = "approved") -> str:
    """A review in the form of the gate.

    Args:
        head: the head it reviewed.
        verdict: what it says.

    Returns:
        The comment.
    """
    return f"## Adversarial review\n\nReviewed: {head}\n\nVerdict: {verdict}"


def reviews(found: any_state.State, ask: actions.Ask = ASK) -> Sequence[str]:
    """Run the review action and say what it wrote.

    Args:
        found: the state.
        ask: what the caller gives.

    Returns:
        The comments, in order.
    """
    return pat.texts_of(machine.next_rule(found).do, found, ask)


def unreviewed(**over: object) -> s.Subjected:
    """Read the world's PR whose Plan check has passed, as an unreviewed head.

    Args:
        **over: fields of the PR to replace.

    Returns:
        The state.
    """
    return pat.narrowed(pat.planned(**over), s.Subjected, Tag.UNREVIEWED)


def approved_head(*after: str) -> Sequence[str]:
    """The thread of a PR whose head was approved by the queue's review.

    Args:
        *after: the comments after it.

    Returns:
        The comments.
    """
    return [world.PLAN_OK, world.review(), *after]


def first_line(text: str) -> str:
    """The first line of a comment.

    Args:
        text: the comment.

    Returns:
        The line.
    """
    return text.split("\n")[0]


def counted(kind: Tag, count: int, ask: actions.Ask = ASK, **over: object) -> None:
    """Assert that a PR is of a state type and its review writes some comments.

    Args:
        kind: the state type.
        count: how many comments the review writes.
        ask: what the caller gives.
        **over: fields of the PR to replace.
    """
    found = pat.state(**over)
    pat.typed(found, kind)
    assert_that(reviews(found, ask), has_length(count))


class TestForms(unittest.TestCase):
    """The state carries the forms of the repository."""

    def test_a_repository_without_a_gate_is_the_queues_form(self) -> None:
        """One comment."""
        found = unreviewed(statuses=OTHER)
        pat.same(found.subject.forms, [kinds.Form.INDEPENDENT])
        assert_that(reviews(found), has_length(1))

    def test_a_gate_adds_its_form_after_the_queues(self) -> None:
        """Two comments, each in its form."""
        found = unreviewed(statuses=GATE)
        first, second = reviews(found)
        pat.has(first, "Independent review")
        pat.same(first_line(second), "## Adversarial review")

    def test_a_required_gate_with_no_status_adds_its_form(self) -> None:
        """A gate that failed to start has no status, and the rules name it."""
        found = unreviewed(rules=REQUIRING_GATE)
        pat.same(found.subject.forms, [kinds.Form.INDEPENDENT, kinds.Form.ADVERSARIAL])
        written = [first_line(text) for text in reviews(found)]
        pat.same(len(written), 2)
        pat.same(written[1], "## Adversarial review")

    def test_a_draft_with_a_required_gate_is_the_queues_form_alone(self) -> None:
        """The draft rule holds when the gate is known from the rules."""
        plan = pat.plan_only("fine")
        counted(
            Tag.DRAFT_UNREVIEWED,
            1,
            plan,
            draft=True,
            rules=REQUIRING_GATE,
            thread=PLANNED,
        )

    def test_a_draft_is_reviewed_in_the_queues_form_alone(self) -> None:
        """A Plan review must not approve the head at the gate."""
        plan = pat.plan_only("fine")
        counted(
            Tag.DRAFT_UNREVIEWED, 1, plan, draft=True, statuses=GATE, thread=PLANNED
        )

    def test_an_edited_plan_is_reviewed_in_both(self) -> None:
        """A review of an edited Plan is written in each form."""
        edited = [world.PLAN_OK, world.review(digest="ab12")]
        counted(Tag.PLAN_EDITED, 2, statuses=GATE, thread=edited)

    def test_a_refused_review_is_reviewed_in_both(self) -> None:
        """A review the lint refused is written again in each form."""
        counted(Tag.REVIEW_REFUSED, 2, statuses=REFUSED)


class TestUngated(unittest.TestCase):
    """The queue approves a head that the gate has not seen approved."""

    def test_an_approved_head_with_no_gate_review_is_ungated(self) -> None:
        """Only the gate's form is missing, and only it is written."""
        found = pat.state(statuses=GATE)
        pat.moves(found, Tag.UNGATED, Verb.REVIEW)
        found = pat.narrowed(found, s.Subjected, Tag.UNGATED)
        (text,) = reviews(found)
        pat.same(first_line(text), "## Adversarial review")
        pat.briefed(found, "the gate has no")

    def test_the_gate_review_of_the_head_ends_it(self) -> None:
        """After the write the head is an ordinary approved head."""
        thread = approved_head(gate_comment())
        pat.state_is(Tag.CHECKS_PENDING, statuses=GATE, thread=thread)

    def test_a_gate_review_of_another_head_does_not(self) -> None:
        """A push is reviewed again."""
        thread = approved_head(gate_comment("b" * 40))
        pat.state_is(Tag.UNGATED, statuses=GATE, thread=thread)

    def test_a_gate_review_that_does_not_approve_does_not(self) -> None:
        """Changes needed is not an approval."""
        no = gate_comment(verdict="changes needed")
        pat.state_is(Tag.UNGATED, statuses=GATE, thread=approved_head(no))

    def test_the_written_review_is_read_back(self) -> None:
        """Round trip: what the action writes ends the state."""
        (text,) = reviews(pat.state(statuses=GATE))
        thread = approved_head(text)
        pat.state_is(Tag.CHECKS_PENDING, statuses=GATE, thread=thread)


MALFORMED = (
    "The newest review has a code fence; use inline code",
    "The newest review has HTML; use plain text",
    "The newest review has a link or footnote definition",
    "The newest review has invisible characters",
    "The newest review has non-ASCII letters or marks",
    "The newest review's first line is not exactly ## Adversarial review",
    "The newest review has no single exact Verdict line",
    "Approved, but not with one line Reviewed: <head SHA>",
    "The newest review was edited: a new verdict needs a new comment",
    "The newest review is a formal review: only a comment can approve",
)


def gate_says(description: str) -> str:
    """The gate's pending status with the reason it gives.

    Args:
        description: the status description.

    Returns:
        The slurped text.
    """
    row = pat.status_row("adversarial-review", "pending", description=description)
    return pat.slurp_statuses(row)


class TestMalformedGateReview(unittest.TestCase):
    """A gate that refuses the newest review waits for a new comment (pitboss#686)."""

    def test_each_reason_of_the_gate_has_the_review_written_again(self) -> None:
        """The comment reads as approved, the gate refuses it: both forms again."""
        thread = approved_head(gate_comment())
        for reason in MALFORMED:
            with self.subTest(reason=reason):
                found = pat.state(statuses=gate_says(reason), thread=thread)
                pat.moves(found, Tag.REVIEW_REFUSED, Verb.REVIEW)
                assert_that(reviews(found), has_length(2))

    def test_the_gates_other_pending_reasons_are_a_wait(self) -> None:
        """No comment of ours ends them: no review yet, and a verdict of changes."""
        thread = approved_head(gate_comment())
        for reason in (
            "No adversarial review yet",
            "Adversarial review: changes needed",
            "Adversarial review: changes needed (a formal review)",
            "The newest review could not be read",
            "A Request changes review stands until dismissed",
        ):
            with self.subTest(reason=reason):
                statuses = gate_says(reason)
                pat.state_is(Tag.CHECKS_PENDING, statuses=statuses, thread=thread)

    def test_a_reason_of_a_status_that_is_not_pending_is_not_a_refused_review(
        self,
    ) -> None:
        """Only a pending gate waits for a comment: a red one is a red check."""
        row = pat.status_row("adversarial-review", "failure", description=MALFORMED[0])
        statuses = pat.slurp_statuses(row)
        pat.state_is(
            Tag.CHECK_RED, statuses=statuses, thread=approved_head(gate_comment())
        )


def gate_of(ask: actions.Ask) -> str:
    """Compose the gate's form.

    Args:
        ask: what the caller gives.

    Returns:
        The comment.
    """
    return composed.gate_text(ask, s.Ungated(pr=PR, subject=SUBJECT))


class TestGateForm(unittest.TestCase):
    """What the gate reads of a comment, which the action cannot fail."""

    def test_the_form_holds_for_hostile_grounds(self) -> None:
        """Exactly one verdict line and one reviewed line, ASCII, no fence or tag."""
        text = gate_of(checked(pat.approving(HOSTILE)))
        pat.same(first_line(text), "## Adversarial review")
        pat.same(pat.lines_with(text, "Verdict:"), ["Verdict: approved"])
        pat.same(pat.lines_with(text, "Reviewed:"), [f"Reviewed: {PR.head}"])
        pat.same(text.isascii(), True)
        pat.same(re.search(r"```|~~~|<[A-Za-z/!]|^\s*\[.*\]:", text, re.M), None)
        pat.same(set(text) <= PRINTABLE, True)

    def test_the_verdict_approves_only_when_every_grade_does(self) -> None:
        """One grade that asks for changes is the verdict."""
        grades = (kinds.Grade.APPROVED, kinds.Grade.CHANGES_NEEDED)
        text = gate_of(checked(actions.Ask(text="no", execution=grades)))
        pat.same(text.split("\n")[-1], "Verdict: changes needed")
