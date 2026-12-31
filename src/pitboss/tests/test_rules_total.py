"""Every tag has an action, a bounded wait, a cited owner or ended (pitboss#611).

The state machine has no rule that only says the state to a person: a state that
waits names the event it waits on and a bound, and a state only the owner can act
on cites the owner's ruling.
"""

import datetime
import re
import unittest

from hamcrest import assert_that, equal_to, greater_than, is_, less_than_or_equal_to

from pitboss import dispatch, machine, ready, slots, sweeping, worktrees
from pitboss.kinds import Action as Verb, Awaited, Ended, Owner, Tag, Wait

CITED = re.compile(
    r"https://github\.com/dev-skill-up/pitboss/blob/[0-9a-f]{40}/\S+#L\d+(?:-L\d+)?"
)
LONGEST = datetime.timedelta(days=30)
RUN_BY = {
    *dispatch.ACTIONS,
    *sweeping.ACTIONS,
    *ready.ACTIONS,
    *worktrees.ACTIONS,
    *slots.ACTIONS,
}


def acts(tag: Tag, do: Verb) -> None:
    """Assert that an action is run by a table of actions.

    Args:
        tag: the state.
        do: the action.
    """
    assert_that(do in RUN_BY, is_(True), tag.name)


def waits(tag: Tag, do: Wait) -> None:
    """Assert that a wait names an event and a bound.

    Args:
        tag: the state.
        do: the wait.
    """
    assert_that(isinstance(do.on, Awaited), is_(True), tag.name)
    assert_that(do.until, greater_than(datetime.timedelta(0)))
    assert_that(do.until, less_than_or_equal_to(LONGEST))


def owns(tag: Tag, do: Owner) -> None:
    """Assert that an owner's state cites the ruling.

    Args:
        tag: the state.
        do: the owner's rule.
    """
    assert_that(bool(CITED.fullmatch(do.ruling)), is_(True), tag.name)


class TestEveryTag(unittest.TestCase):
    """Every tag."""

    def test_a_state_is_never_reported(self) -> None:
        """No action is the instruction to read the line."""
        assert_that({v.name for v in Verb}.isdisjoint({"REPORT"}), is_(True))

    def test_every_tag_has_an_action_a_bounded_wait_or_a_cited_owner(self) -> None:
        """Walk every tag."""
        for tag in Tag:
            do = machine.RULES[tag].do
            if isinstance(do, Verb):
                acts(tag, do)
            elif isinstance(do, Wait):
                waits(tag, do)
            elif isinstance(do, Ended):
                assert_that(tag.name.startswith("PULL_"), is_(True), tag.name)
            else:
                owns(tag, do)

    def test_relock_maps_to_the_merge_action(self) -> None:
        """A relock is merged on a passing pins-check."""
        assert_that(machine.RULES[Tag.RELOCK].do, equal_to(Verb.MERGE_RELOCK))
