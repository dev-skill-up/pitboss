"""The parser: one state for each case, Unparseable for each unknown."""

import json
import unittest

from hamcrest import assert_that, equal_to, has_length

from pitboss import digests
from pitboss import machine
from pitboss.kinds import Owner, Tag
from pitboss import states as s

from . import shapes, world
from .patterns import narrowed
from .doubles import REF

E2E = {"draft": True, "changed": ["e2e/a.spec"]}
E2E_LABEL = {"labels": [{"name": "e2e"}]}
E2E_FAILED = [("e2e (perf)", "completed", "failure")]
WHY_HOLD = {"why": "hold"}
PRESSURE = {"gates": {"pressure": True}}
CHANGES = {"execution": "changes needed"}
# Two refusals, a ruling and its steps done (pitboss#617, keyword: steps-done).
ANSWERED = [
    world.PLAN_OK,
    CHANGES,
    CHANGES,
    f"Opus ruling at head {world.HEAD}.\nRuling: do these steps",
    f"Ruling steps done at head {world.HEAD}.",
]


class TestHeld(unittest.TestCase):
    """States."""

    def test_mergeable(self) -> None:
        """A good PR is mergeable and has its handle."""
        shapes.sweep_kinds(
            self,
            [
                (Tag.MERGEABLE, {}, {"pr.number": 3, "pr.head": world.HEAD}),
                (Tag.MERGEABLE, {}, {"pr.branch": "branch", "pr.fixes": [REF]}),
            ],
        )

    def test_held(self) -> None:
        """What holds a PR."""
        shapes.sweep_kinds(
            self,
            [
                (
                    Tag.HELD,
                    {"labels": [{"name": "hold"}]},
                    {"why": "hold label", "waiting": "merge"},
                ),
                (Tag.HELD, {"gates": {"hold": True}}, WHY_HOLD),
                (Tag.HELD, PRESSURE, {"why": "runner pressure"}),
            ],
        )

    def test_held_or_not_by_what_it_waits_for(self) -> None:
        """Pressure holds a dispatch, not an undraft; a pending check is no hold."""
        pending = {"gates": {"hold": True}, "run": [("ci", "queued", None)]}
        shapes.sweep_kinds(
            self,
            [
                (Tag.HELD, {**PRESSURE, **E2E}, {}),
                (Tag.DRAFT_APPROVED, {**PRESSURE, "draft": True}, {}),
                (
                    Tag.HELD,
                    {"gates": {"hold": True}, "draft": True},
                    {"waiting": "undraft"},
                ),
                (Tag.CHECKS_PENDING, pending, {}),
            ],
        )

    def test_tickets_in_the_subject(self) -> None:
        """Tickets in the subject."""
        text = json.dumps([{"number": 7, "body": "hello"}])
        comments = world.comments(world.PLAN_OK)
        found = shapes.read_green(comments, tickets=[(REF, text)])
        found = narrowed(found, s.Subjected, Tag.UNREVIEWED)
        wanted = [(REF, digests.text_digest("hello"))]
        assert_that(found.subject.tickets, equal_to(wanted))

    def test_ticket_unreadable(self) -> None:
        """Ticket unreadable."""
        shapes.refused(shapes.read(tickets=[(REF, "[]")]), shapes.ISSUE, "object")

    def test_ruling_steps(self) -> None:
        """Ruling steps."""
        thread = [{}, "Opus ruling\nRuling: do these steps first"]
        shapes.stated(Tag.RULING_STEPS, thread=thread)


class TestGated(unittest.TestCase):
    """States."""

    def test_the_pull_itself(self) -> None:
        """What is wrong with the PR itself, before any review."""
        shapes.sweep_kinds(
            self,
            [
                (Tag.NO_SECTIONS, {"body": "## Plan\nx\n"}, {"missing": ["Execution"]}),
                (Tag.NO_SECTIONS, {"body": None}, {"missing": ["Plan", "Execution"]}),
                (Tag.CONFLICT, {"mergeable_state": "dirty"}, {}),
                (
                    Tag.CHECK_RED,
                    {"run": [("ci", "completed", "failure")]},
                    {"failed": ["ci"]},
                ),
                (Tag.CHECKS_PENDING, {"run": [("ci", "in_progress", None)]}, {}),
                (Tag.CHECKS_PENDING, {"run": []}, {}),
            ],
        )

    def test_the_plan(self) -> None:
        """What the plan checks and the rulings say."""
        owner = "Opus ruling\nRuling: escalate to the owner"
        shapes.sweep_kinds(
            self,
            [
                (
                    Tag.RULING_OWNER,
                    {"thread": [owner]},
                    {"words": "escalate to the owner"},
                ),
                (Tag.PLAN_UNCHECKED, {"thread": []}, {}),
                (Tag.PLAN_REFUSED, {"thread": [world.PLAN_NO]}, {"grounds": "thin"}),
                (Tag.UNREVIEWED, {"thread": [world.PLAN_NO, world.PLAN_OK]}, {}),
            ],
        )

    def test_the_review_is_of_this_head(self) -> None:
        """A review of another head is no review of this one."""
        elsewhere = shapes.plan_then(head="b" * 40)
        shapes.sweep_kinds(
            self,
            [
                (
                    Tag.UNREVIEWED,
                    {"thread": [world.PLAN_OK]},
                    {"subject.plan_digest": world.PLAN},
                ),
                (Tag.UNREVIEWED, {"thread": elsewhere}, {}),
                (Tag.MERGEABLE, {"thread": shapes.plan_then(head="aaaaaaa")}, {}),
            ],
        )


class TestGraded(unittest.TestCase):
    """States."""

    def test_the_grades(self) -> None:
        """What each grade of a review makes of the PR."""
        ungraded = shapes.plan_then(plan=None, execution=None)
        shapes.sweep_kinds(
            self,
            [
                (
                    Tag.PLAN_EDITED,
                    {"thread": shapes.plan_then(digest="0" * 16)},
                    {"pinned": "0" * 16},
                ),
                (Tag.UNREVIEWED, {"thread": ungraded}, {}),
            ],
        )

    def test_a_review_of_the_plan_only(self) -> None:
        """A review that grades no Execution leaves a PR unreviewed, a draft ok."""
        plan_only = shapes.plan_then(execution=None)
        shapes.sweep_kinds(
            self,
            [
                (Tag.UNREVIEWED, {"thread": plan_only}, {}),
                (Tag.DRAFT_APPROVED, {"draft": True, "thread": plan_only}, {}),
            ],
        )

    def test_the_verdicts(self) -> None:
        """A review that wants changes rejects, and again when it is repeated."""
        bad = [world.PLAN_OK, CHANGES, CHANGES]
        shapes.sweep_kinds(
            self,
            [
                (
                    Tag.REJECTED,
                    {"thread": [world.PLAN_OK, CHANGES]},
                    {"reasons": ["because"]},
                ),
                (Tag.REJECTED_AGAIN, {"thread": bad}, {"reasons": has_length(2)}),
            ],
        )

    def test_the_steps_of_a_ruling_are_done(self) -> None:
        """The steps done answer the refusals before them (pitboss#617).

        The Plan is checked again, a refused plan check is refused again, and the
        first review after it that asks for changes pauses the PR for the owner
        (pitboss#619, keyword: steps-done).
        """
        after = [*ANSWERED, world.PLAN_OK]
        paused = Tag.REJECTED_AFTER_RULING
        shapes.sweep_kinds(
            self,
            [
                (Tag.PLAN_UNCHECKED, {"thread": ANSWERED}, {}),
                (Tag.PLAN_REFUSED, {"thread": [*ANSWERED, world.PLAN_NO]}, {}),
                (Tag.UNREVIEWED, {"thread": after}, {}),
                (paused, {"thread": [*after, CHANGES]}, {"reasons": has_length(1)}),
                (paused, {"thread": [*after, CHANGES, CHANGES]}, {}),
                (Tag.MERGEABLE, {"thread": [*after, world.review()]}, {}),
            ],
        )

    def test_a_review_after_the_steps_goes_to_the_owner(self) -> None:
        """Its rule is the owner's pause, cited, never a push or a ruling."""
        found = shapes.pull_of({"thread": [*ANSWERED, world.PLAN_OK, CHANGES]})
        ruling = f"{machine.RULES_OF_THE_SWEEP}#L328-L333"
        expected = Owner(ruling=ruling, paused=True)
        assert_that(machine.RULES[found.tag].do, equal_to(expected))

    def test_a_draft(self) -> None:
        """A draft is approved, or needs its e2e, or is red."""
        green = [("ci", "completed", "success"), ("e2e (perf)", "completed", "success")]
        skipped = [
            ("e2e (${{ matrix.group }})", "completed", "skipped"),
            ("e2e-lint", "completed", "success"),
            ("e2e (perf)", "in_progress", None),
        ]
        shapes.sweep_kinds(
            self,
            [
                (Tag.DRAFT_APPROVED, {"draft": True}, {}),
                (Tag.DRAFT_NEEDS_E2E, E2E, {}),
                (Tag.DRAFT_APPROVED, {**E2E, **E2E_LABEL}, {}),
                (Tag.DRAFT_APPROVED, {**E2E, "run": green}, {}),
                (Tag.DRAFT_NEEDS_E2E, {**E2E, "run": skipped}, {}),
                (Tag.CHECK_RED, {**E2E, "run": E2E_FAILED}, {}),
            ],
        )

    def test_untrusted_comment_ignored(self) -> None:
        """Untrusted comment ignored."""
        comments = world.comments(world.review(), who="CONTRIBUTOR")
        shapes.checked_tag(shapes.read_green(comments), Tag.PLAN_UNCHECKED)
