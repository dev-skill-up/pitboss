"""The state machine: one rule for every state type, read from the type only."""

import dataclasses
import unittest

from hamcrest import assert_that, equal_to, is_

from pitboss import machine
from pitboss import states as s
from pitboss.states import Action as Verb

from .doubles import mergeable

TYPES = [
    *s.PullState.__args__,
    *s.TicketState.__args__,
    s.Unparseable,
]


class TestMachine(unittest.TestCase):
    """Machine."""

    def test_every_state_has_a_rule(self) -> None:
        """Every state has a rule."""
        assert_that(set(machine.RULES), equal_to(set(TYPES)))

    def test_every_follower_is_a_state(self) -> None:
        """Every follower is a state."""
        followers = {t for r in machine.RULES.values() for t in r.then}
        assert_that(followers <= set(TYPES), is_(True))

    def test_rule_of_a_state(self) -> None:
        """Rule of a state."""
        pr = s.Handle(number=1, head="h", branch="b", fixes=())
        assert_that(
            machine.next_rule(mergeable(pr)).do,
            equal_to(Verb.MERGE),
        )
        assert_that(
            machine.next_rule(s.Conflict(pr=pr)).do, equal_to(Verb.UPDATE_BRANCH)
        )

    def test_unparseable_is_reported(self) -> None:
        """Unparseable is reported."""
        bad = s.Unparseable(number=0, source=s.Source.PULL, field="x", value="y")
        assert_that(machine.next_rule(bad).do, equal_to(Verb.REPORT))  # noqa: SLD801

    def test_rules_are_frozen(self) -> None:
        """Rules are frozen."""
        rule = machine.then_do(Verb.REPORT)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            rule.do = Verb.MERGE  # type: ignore[misc]
