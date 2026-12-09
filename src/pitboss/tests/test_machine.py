"""The state machine: one rule for every state tag, read from the tag only."""

import dataclasses
import unittest

from hamcrest import assert_that, is_

from pitboss import machine
from pitboss import states as s
from pitboss import handles
from pitboss import kinds
from pitboss.kinds import Action as Verb, Tag

from .doubles import mergeable
from .patterns import next_is, same


class TestMachine(unittest.TestCase):
    """Machine."""

    def test_every_state_has_a_rule(self) -> None:
        """Every state has a rule."""
        same(set(machine.RULES), set(Tag))

    def test_every_follower_is_a_state(self) -> None:
        """Every follower is a state."""
        followers = {t for r in machine.RULES.values() for t in r.then}
        assert_that(followers <= set(Tag), is_(True))

    def test_rule_of_a_state(self) -> None:
        """Rule of a state."""
        pr = handles.Handle(number=1, head="h", branch="b", fixes=())
        same(machine.next_rule(mergeable(pr)).do, Verb.MERGE)
        same(machine.next_rule(s.Conflict(pr=pr)).do, Verb.UPDATE_BRANCH)

    def test_unparseable_is_filed_as_a_bug(self) -> None:
        """Unparseable is a ticket for pitboss."""
        bad = kinds.Unparseable(
            number=0, source=kinds.Source.PULL, field="x", value="y"
        )
        next_is(bad, Verb.FILE_BUG)

    def test_rules_are_frozen(self) -> None:
        """Rules are frozen."""
        rule = machine.then_do(Verb.ENQUEUE)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            setattr(rule, "do", Verb.MERGE)
