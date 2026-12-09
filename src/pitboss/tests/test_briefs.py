"""Briefs: one for each state, from its fields only."""

import unittest
from collections.abc import Sequence

from pitboss import briefs
from pitboss import states as s
import pitboss.any_state as any_state
import pitboss.ticket_states as ticket_states
from pitboss import handles
from pitboss import kinds
from . import world
from .doubles import mergeable
from .patterns import has

PR = handles.Handle(number=3, head="hh", branch="br", fixes=())
SUBJECT = s.Subject(body_digest="b", plan_digest="p", tickets=(), markup=())
BAD = kinds.Unparseable(number=3, source=kinds.Source.PULL, field="draft", value="'x'")

CASES: Sequence[tuple[any_state.State, str]] = [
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
    (s.Rejected(pr=PR, reasons=["no"], tag=kinds.Tag.REJECTED_AFTER_RULING), "owner"),
    (s.RejectedAgain(pr=PR, reasons=["no", "never"], subject=SUBJECT), "never"),
    (s.DraftNeedsE2E(pr=PR), "e2e"),
    (s.DraftApproved(pr=PR), "ready"),
    (s.ChecksPending(pr=PR, pending=["ci"]), "ci"),
    (mergeable(PR), "merge"),
    (s.Held(pr=PR, waiting="merge", why="hold label"), "hold label"),
    (ticket_states.Unprioritized(number=7), "skip"),
    (ticket_states.TicketNeedsPr(number=7, form=world.form()), "Do"),
    (ticket_states.TicketHasPr(number=7, pull=3), "#3"),
    (BAD, "fix the parsing issue"),
]


class TestBriefs(unittest.TestCase):
    """Briefs."""

    def test_each_state_has_a_brief_with_its_fields(self) -> None:
        """Each state has a brief with its fields."""
        for state, word in CASES:
            has(briefs.brief(state), word)

    def test_unparseable_names_its_reason(self) -> None:
        """Unparseable names its reason."""
        text = briefs.brief(BAD)
        has(text, "PULL")
        has(text, "draft")
        has(text, "'x'")
