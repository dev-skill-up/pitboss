"""The state machine: one rule for every state type, read from the type only."""

import dataclasses
import unittest

from hamcrest import assert_that, equal_to, is_

from pitboss import machine
from pitboss import states as s
from pitboss.states import Action as A

TYPES = [
    *s.PullState.__args__,
    *s.TicketState.__args__,
    s.Unparseable,
]


class TestMachine(unittest.TestCase):
    def test_every_state_has_a_rule(self) -> None:
        assert_that(set(machine.RULES), equal_to(set(TYPES)))

    def test_every_follower_is_a_state(self) -> None:
        followers = {t for r in machine.RULES.values() for t in r.then}
        assert_that(followers <= set(TYPES), is_(True))

    def test_rule_of_a_state(self) -> None:
        pr = s.Handle(number=1, head="h", branch="b", node="n", fixes=())
        assert_that(machine.next_rule(s.Mergeable(pr=pr)).do, equal_to(A.MERGE))
        assert_that(machine.next_rule(s.Conflict(pr=pr)).do, equal_to(A.UPDATE_BRANCH))

    def test_unparseable_is_reported(self) -> None:
        bad = s.Unparseable(number=0, source=s.Source.PULL, field="x", value="y")
        assert_that(machine.next_rule(bad).do, equal_to(A.REPORT))

    def test_rules_are_frozen(self) -> None:
        rule = machine.rule(A.REPORT)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            rule.do = A.MERGE  # type: ignore[misc]
