"""A repository's gate has a review form of its own; the state says which to write."""

import json
import re
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, contains_string, equal_to, has_length, instance_of

from pitboss import actions, briefs, composed, machine
from pitboss import states as s
from pitboss.states import Action as Verb

from . import world
from .doubles import PR, SUBJECT, checked, ran

GATE = json.dumps(  # noqa: SLD801
    [{"statuses": [{"id": 1, "context": "adversarial-review", "state": "pending"}]}]
)
OTHER = json.dumps(  # noqa: SLD801
    [{"statuses": [{"id": 1, "context": "text-lint", "state": "success"}]}]
)
REFUSED = json.dumps(
    [
        {
            "statuses": [
                {
                    "id": 2,
                    "context": "guidelines-lint",
                    "state": "failure",
                    "description": "review: no",
                    "updated_at": "2099-01-01T00:00:00Z",
                },
                {"id": 1, "context": "adversarial-review", "state": "pending"},
            ]
        }
    ]
)
ASK = checked(actions.Ask(text="fine", execution=(s.Grade.APPROVED,)))  # noqa: SLD801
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


def written(found: s.State, ask: actions.Ask = ASK) -> Sequence[str]:
    """Run the review action and say what it wrote.

    Args:
        found: the state.
        ask: what the caller gives.

    Returns:
        The comments, in order.
    """
    do = machine.next_rule(found).do
    _, wrote = ran(do, found, ask)
    return [w.text for w in wrote]


class TestForms(unittest.TestCase):
    """The state carries the forms of the repository."""

    def test_a_repository_without_a_gate_is_the_queues_form(self) -> None:
        """One comment."""
        found = world.state(thread=[world.PLAN_OK], statuses=OTHER)
        assert isinstance(found, s.Unreviewed)
        assert_that(found.subject.forms, equal_to([s.Form.INDEPENDENT]))
        assert_that(written(found), has_length(1))

    def test_a_gate_adds_its_form_after_the_queues(self) -> None:
        """Two comments, each in its form."""
        found = world.state(thread=[world.PLAN_OK], statuses=GATE)
        assert isinstance(found, s.Unreviewed)
        first, second = written(found)
        assert_that(first, contains_string("Independent review"))
        assert_that(second.split("\n")[0], equal_to("## Adversarial review"))

    def test_a_draft_is_reviewed_in_the_queues_form_alone(self) -> None:
        """A Plan review must not approve the head at the gate."""
        found = world.state(draft=True, thread=[world.PLAN_OK], statuses=GATE)
        assert isinstance(found, s.DraftUnreviewed)
        plan = checked(actions.Ask(text="fine"))
        assert_that(written(found, plan), has_length(1))

    def test_an_edited_plan_is_reviewed_in_both(self) -> None:
        """A review of an edited Plan is written in each form."""
        found = world.state(
            statuses=GATE,
            thread=[world.PLAN_OK, world.review(digest="ab12")],  # noqa: SLD801
        )
        assert isinstance(found, s.PlanEdited)
        assert_that(written(found), has_length(2))

    def test_a_refused_review_is_reviewed_in_both(self) -> None:
        """A review the lint refused is written again in each form."""
        found = world.state(statuses=REFUSED)
        assert isinstance(found, s.ReviewRefused)
        assert_that(written(found), has_length(2))


class TestUngated(unittest.TestCase):
    """The queue approves a head that the gate has not seen approved."""

    def test_an_approved_head_with_no_gate_review_is_ungated(self) -> None:
        """Only the gate's form is missing, and only it is written."""
        found = world.state(statuses=GATE)
        assert isinstance(found, s.Ungated)
        assert_that(machine.next_rule(found).do, equal_to(Verb.REVIEW))  # noqa: SLD801
        (text,) = written(found)
        assert_that(text.split("\n")[0], equal_to("## Adversarial review"))
        said = briefs.brief(found)
        assert_that(said, contains_string("the gate has no"))

    def test_the_gate_review_of_the_head_ends_it(self) -> None:
        """After the write the head is an ordinary approved head."""
        found = world.state(
            statuses=GATE, thread=[world.PLAN_OK, world.review(), gate_comment()]
        )
        assert_that(found, instance_of(s.ChecksPending))  # noqa: SLD801

    def test_a_gate_review_of_another_head_does_not(self) -> None:
        """A push is reviewed again."""
        found = world.state(
            statuses=GATE,
            thread=[world.PLAN_OK, world.review(), gate_comment("b" * 40)],
        )
        assert_that(found, instance_of(s.Ungated))  # noqa: SLD801

    def test_a_gate_review_that_does_not_approve_does_not(self) -> None:
        """Changes needed is not an approval."""
        found = world.state(
            statuses=GATE,
            thread=[
                world.PLAN_OK,
                world.review(),
                gate_comment(verdict="changes needed"),
            ],
        )
        assert_that(found, instance_of(s.Ungated))  # noqa: SLD801

    def test_the_written_review_is_read_back(self) -> None:
        """Round trip: what the action writes ends the state."""
        found = world.state(statuses=GATE)
        (text,) = written(found)
        again = world.state(statuses=GATE, thread=[world.PLAN_OK, world.review(), text])
        assert_that(again, instance_of(s.ChecksPending))  # noqa: SLD801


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
        text = gate_of(
            checked(actions.Ask(text=HOSTILE, execution=(s.Grade.APPROVED,)))
        )
        lines = text.split("\n")
        assert_that(lines[0], equal_to("## Adversarial review"))
        assert_that(
            [x for x in lines if "Verdict:" in x],  # noqa: SLD801
            equal_to(["Verdict: approved"]),  # noqa: SLD801
        )
        assert_that(
            [x for x in lines if "Reviewed:" in x],  # noqa: SLD801
            equal_to([f"Reviewed: {PR.head}"]),  # noqa: SLD801
        )
        assert_that(text.isascii(), equal_to(True))
        assert_that(
            re.search(r"```|~~~|<[A-Za-z/!]|^\s*\[.*\]:", text, re.M), equal_to(None)
        )
        assert_that(
            all(c in "\n\t" or " " <= c <= "~" for c in text),  # noqa: SLD801
            equal_to(True),  # noqa: SLD801
        )  # noqa: SLD801

    def test_the_verdict_approves_only_when_every_grade_does(self) -> None:
        """One grade that asks for changes is the verdict."""
        grades = (s.Grade.APPROVED, s.Grade.CHANGES_NEEDED)
        text = gate_of(checked(actions.Ask(text="no", execution=grades)))
        assert_that(text.split("\n")[-1], equal_to("Verdict: changes needed"))
