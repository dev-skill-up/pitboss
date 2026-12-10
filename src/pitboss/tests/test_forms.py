"""The forms the old tooling wrote, read as the states they are."""

import unittest

from pitboss import digests
from pitboss import states as s
from pitboss.kinds import Action as Verb, Tag

from . import shapes, world
from . import patterns as pat
from .said import passing
from .patterns import narrowed

OLD_REVIEW = f"Verdict: changes needed. Reviewed head {world.HEAD}."
OLD_PLAN_CHECK = (
    "Plan check\nPlan check: refused, Done-when edit findings: 1\n"
    f"Plan-digest: {world.PLAN}"
)


BODY_NOW = digests.text_digest(world.BODY)


def ruling_at(head: str, body: str) -> str:
    """Write a ruling that names a head and a body.

    Args:
        head: the head it names.
        body: the body digest it names.

    Returns:
        The comment.
    """
    return f"Opus ruling at head {head}.\nRuling: do these steps\nBody: {body}\n\ngo"


FREE_FORM = f"Plan check of acme/widgets#7 at {world.HEAD}: ok"


class TestOldForms(unittest.TestCase):
    """Old forms."""

    def test_free_form_plan_check_is_ordinary(self) -> None:
        """A comment that starts with the words but not the form is ordinary."""
        shapes.sweep_kinds(
            self,
            [(Tag.PLAN_UNCHECKED, {"thread": [FREE_FORM]}, {})],
        )

    def test_old_forms_are_read(self) -> None:
        """A grade with a note, an old verdict and an old plan check are read."""
        qualified = shapes.plan_then(plan="approved (fixed)")
        shapes.sweep_kinds(
            self,
            [
                (
                    Tag.MERGEABLE,
                    {"thread": qualified},
                    {},
                ),
                (Tag.PLAN_REFUSED, {"thread": [OLD_PLAN_CHECK]}, {}),
                (Tag.REJECTED, {"thread": [world.PLAN_OK, OLD_REVIEW]}, {}),
            ],
        )

    def test_old_forms_are_refused(self) -> None:
        """A qualifier does not make an unknown word known."""
        shapes.sweep_thread(
            self,
            [
                ("Plan", [{"plan": "maybe (fixed)"}]),
                ("Plan check", ["Plan check\nPlan check: later, maybe"]),
                ("Ruling", [f"Opus ruling at head {world.HEAD}."]),
            ],
        )

    def test_rulings_with_steps(self) -> None:
        """The steps of a ruling are pending until the PR is changed."""
        steps = f"Opus ruling at head {world.HEAD}.\nSteps: 1. do it"
        unchanged = ruling_at(world.HEAD, BODY_NOW)
        body = ruling_at(world.HEAD, "0" * 16)
        head = ruling_at("b" * 40, BODY_NOW)
        shapes.sweep_kinds(
            self,
            [
                (Tag.RULING_STEPS, {"thread": [steps]}, {"steps": "1. do it"}),
                (Tag.RULING_STEPS, {"thread": [unchanged]}, {}),
                (Tag.UNREVIEWED, {"thread": [world.PLAN_OK, body]}, {}),
                (Tag.UNREVIEWED, {"thread": [world.PLAN_OK, head]}, {}),
            ],
        )


class TestPlanEdited(unittest.TestCase):
    """A Plan whose digest has no plan check is checked before any review."""

    def test_a_plan_edit_needs_a_plan_check(self) -> None:
        """The steps edited the Plan: the old check is of the old digest."""
        zeros = "0" * 16
        old = f"Plan check\nPlan check: ok\nPlan-digest: {zeros}"
        refused = f"Plan check\nPlan check: refused\nPlan-digest: {zeros}\n\nthin"
        ruling = ruling_at(world.HEAD, zeros)
        checked = [world.PLAN_OK, ruling]
        shapes.sweep_kinds(
            self,
            [
                (Tag.PLAN_UNCHECKED, {"thread": [old, {}, ruling]}, {}),
                (Tag.UNREVIEWED, {"thread": checked}, {}),
                (Tag.PLAN_UNCHECKED, {"thread": [refused]}, {}),
            ],
        )

    def test_the_written_check_covers_the_plan_it_checked(self) -> None:
        """Round trip: the action's comment ends PlanUnchecked."""
        first = pat.state(thread=[])
        first = narrowed(first, s.Subjected, Tag.PLAN_UNCHECKED)
        _, wrote = pat.ran(Verb.PLAN_CHECK, first, passing("fine"))
        found = pat.state(thread=[wrote[0].text])
        shapes.checked_tag(found, Tag.UNREVIEWED)
