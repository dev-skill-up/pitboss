"""A ticket with no priority label is known, and nothing is done about it."""

import json
import unittest

from pitboss import actions, tickets
import pitboss.ticket_states as ticket_states
from pitboss import handles
from pitboss.kinds import Action as Verb

from . import world
from .patterns import briefed, read_filed, same
from .rulings import owned


class TestUnprioritized(unittest.TestCase):
    """A ticket with no priority label."""

    def test_no_priority_label_is_known(self) -> None:
        """Only the owner sets a priority, so a ticket without one is a state."""
        found = read_filed(labels=[{"name": "bug"}])
        same(found, ticket_states.Unprioritized(number=5))

    def test_it_is_the_owners_and_it_is_skipped(self) -> None:
        """Only the owner sets a priority, and the brief says to skip."""
        found = ticket_states.Unprioritized(number=5)
        owned(found)
        briefed(found, "skip")

    def test_a_ticket_with_a_pr_keeps_its_pr_state(self) -> None:
        """A PR that fixes the ticket decides, label or none."""
        issue = json.loads(
            world.as_issue(actions.Write(do=Verb.FILE_TICKET), labels=[])
        )
        found = tickets.ticket(
            issue[0][0], "o/r", {handles.Ref(repo="o/r", number=5): 3}
        )
        same(found, ticket_states.TicketHasPr(number=5, pull=3))
