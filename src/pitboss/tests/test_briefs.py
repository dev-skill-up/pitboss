"""Briefs: one for each state, from its fields only."""

import unittest
from collections.abc import Sequence

from hamcrest import assert_that, contains_string

from pitboss import briefs
from pitboss import states as s
from . import world
from .doubles import mergeable

PR = s.Handle(number=3, head="hh", branch="br", fixes=())  # noqa: SLD801
SUBJECT = s.Subject(body_digest="b", plan_digest="p", tickets=())
BAD = s.Unparseable(number=3, source=s.Source.PULL, field="draft", value="'x'")

CASES: Sequence[tuple[s.State, str]] = [
    (s.RulingSteps(pr=PR, steps="do it", body="b"), "do it"),
    (s.RulingOwner(pr=PR, words="escalate"), "escalate"),
    (s.NoSections(pr=PR, missing=["Plan"]), "Plan"),
    (s.Conflict(pr=PR), "br"),
    (s.CheckRed(pr=PR, failed=["ci"]), "ci"),
    (s.PlanUnchecked(pr=PR, subject=SUBJECT), "Plan"),
    (s.PlanRefused(pr=PR, grounds="thin", subject=SUBJECT), "thin"),
    (s.Unreviewed(pr=PR, subject=SUBJECT), "hh"),
    (s.PlanEdited(pr=PR, subject=SUBJECT, pinned="old"), "old"),
    (s.DraftPlanEdited(pr=PR, subject=SUBJECT, pinned="older"), "older"),
    (s.Outdated(pr=PR, checks=["guidelines-lint"]), "guidelines-lint"),
    (s.Rejected(pr=PR, reasons=["no"]), "no"),
    (s.RejectedAgain(pr=PR, reasons=["no", "never"], subject=SUBJECT), "never"),
    (s.DraftNeedsE2E(pr=PR), "e2e"),
    (s.DraftApproved(pr=PR), "ready"),
    (s.ChecksPending(pr=PR, pending=["ci"]), "ci"),
    (mergeable(PR), "merge"),
    (s.Held(pr=PR, waiting="merge", why="hold label"), "hold label"),
    (s.TicketClosed(number=7), "closed"),
    (s.Unprioritized(number=7), "skip"),
    (s.TicketNeedsPr(number=7, form=world.form()), "Do"),
    (s.TicketHasPr(number=7, pull=3), "#3"),
    (BAD, "fix the parsing issue"),
]


class TestBriefs(unittest.TestCase):
    """Briefs."""

    def test_each_state_has_a_brief_with_its_fields(self) -> None:
        """Each state has a brief with its fields."""
        for state, word in CASES:
            assert_that(briefs.brief(state), contains_string(word))

    def test_unparseable_names_its_reason(self) -> None:
        """Unparseable names its reason."""
        text = briefs.brief(BAD)
        assert_that(text, contains_string("PULL"))
        assert_that(text, contains_string("draft"))
        assert_that(text, contains_string("'x'"))
