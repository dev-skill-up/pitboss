"""A ticket with no priority label is known, and nothing is done about it."""

import json
import unittest

from hamcrest import assert_that, contains_string, equal_to

from pitboss import actions, briefs, machine, tickets
from pitboss import states as s
from pitboss.states import Action as Verb

from . import world


class TestUnprioritized(unittest.TestCase):
    """A ticket with no priority label."""

    def test_no_priority_label_is_known(self) -> None:
        """Only the owner sets a priority, so a ticket without one is a state."""
        write = actions.Write(do=Verb.FILE_TICKET)  # noqa: SLD801
        found = world.read_back(world.as_issue(write, labels=[{"name": "bug"}]))
        assert_that(found, equal_to(s.Unprioritized(number=5)))

    def test_its_action_is_report_and_it_is_skipped(self) -> None:
        """The machine reports it, and the brief says to skip."""
        found = s.Unprioritized(number=5)
        assert_that(machine.next_rule(found).do, equal_to(Verb.REPORT))  # noqa: SLD801
        assert_that(briefs.brief(found), contains_string("skip"))  # noqa: SLD801

    def test_a_ticket_with_a_pr_keeps_its_pr_state(self) -> None:
        """A PR that fixes the ticket decides, label or none."""
        issue = json.loads(
            world.as_issue(actions.Write(do=Verb.FILE_TICKET), labels=[])
        )
        found = tickets.ticket(issue[0][0], "o/r", {s.Ref(repo="o/r", number=5): 3})
        assert_that(found, equal_to(s.TicketHasPr(number=5, pull=3)))
