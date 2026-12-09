"""A block that lacks its item is refused before any write (pitboss#579)."""

import unittest

from pitboss import actions, blocks, outcomes
from pitboss.kinds import Action as Verb

from . import doubles as dbl
from .patterns import same


def block_ticket(spy: actions.Hub) -> outcomes.Outcome:
    """Block a ticket, with no item.

    Args:
        spy: the edge.

    Returns:
        The outcome.
    """
    ask = actions.Ask()
    return blocks.blocked(
        Verb.BLOCK_TICKET, ask, lambda: actions.block_ticket(3, "x", ask, spy)
    )


def block_pull(spy: actions.Hub) -> outcomes.Outcome:
    """Block a PR, with no item.

    Args:
        spy: the edge.

    Returns:
        The outcome.
    """
    ask = actions.Ask()
    return blocks.blocked(Verb.BLOCK, ask, lambda: actions.block(3, ask, spy))


class TestBlockRefusal(unittest.TestCase):
    """The command refuses; the action holds no conditional."""

    def test_a_block_needs_an_item(self) -> None:
        """No item, no write."""
        for blocked in (block_ticket, block_pull):
            with self.subTest(blocked.__name__):
                spy = dbl.Spy()
                same((type(blocked(spy)), spy.recorded), (outcomes.Refused, []))
