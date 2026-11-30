"""Runner pressure holds the push, the PR, the merge and the re-run; a worker starts."""

import unittest
from collections.abc import Mapping, Sequence

from hamcrest import assert_that, contains_string

from pitboss import arguments, briefs, census, cli, machine, pressure, ticket_states
from pitboss.kinds import Action as Verb, Tag

from .cliworld import fake, run
from .patterns import same
from .world import form

NEEDS = ticket_states.TicketNeedsPr(number=8, form=form("U"))
PRESSED = ticket_states.TicketPressed(number=8, form=form("U"))
OTHERS: Sequence[ticket_states.TicketState] = [
    ticket_states.TicketHasPr(number=7, pull=3),
    ticket_states.TicketClosed(number=9),
    ticket_states.TicketConditional(number=5, conditions=["x"]),
]
WORDS = ("no worker", "start no", "hold a worker", "do not start")
COMMANDS: Mapping[str, Sequence[str]] = {
    "next": ["next", "o/r", "--pressure"],
    "next with a hold": ["next", "o/r", "--pressure", "--hold"],
    "act-ticket": ["act-ticket", "o/r", "8", "--pressure"],
}


class TestPressure(unittest.TestCase):
    """Pressure."""

    def test_a_ticket_that_needs_a_pr_is_one_to_start(self) -> None:
        """Under pressure it becomes the state whose PR is held, and only it."""
        same(pressure.GATE[True](NEEDS), PRESSED)
        same([pressure.GATE[True](x) for x in OTHERS], OTHERS)
        same(pressure.GATE[False](NEEDS), NEEDS)

    def test_the_machine_only_reports_it(self) -> None:
        """No PR is opened for it while the runners are under pressure."""
        same(machine.next_rule(PRESSED).do, Verb.REPORT)
        same(machine.next_rule(NEEDS).do, Verb.PR_CREATE)
        same(PRESSED.tag, Tag.TICKET_PRESSED)
        same(census.number_of(PRESSED), 8)

    def test_the_brief_starts_a_worker_and_holds_the_pr(self) -> None:
        """The brief names the work to start and what is held."""
        said = briefs.brief(PRESSED)
        assert_that(said, contains_string("start a worker on U"))
        assert_that(said, contains_string("held by runner pressure"))

    def test_the_commands_start_a_worker_and_hold_the_rest(self) -> None:
        """A free slot gets a ticket, a merge gets the hold, and no PR is made."""
        for name, argv in COMMANDS.items():
            with self.subTest(name):
                table = fake()
                code, out = run(cli.main, *argv, call=table)
                same(code, 0)
                assert_that(out, contains_string("start a worker on U"))
                same([c for c in table.calls if "POST" in c or "PUT" in c], [])
                for words in WORDS:
                    same(words in out.lower(), False)

    def test_the_merge_is_held_and_the_ticket_is_not(self) -> None:
        """The PR of the merge is held; the next ticket is still named."""
        _, out = run(cli.main, "next", "o/r", "--pressure", call=fake())
        assert_that(out, contains_string("PR #3: merge is held by runner pressure"))

    def test_no_text_of_the_command_line_says_to_start_no_worker(self) -> None:
        """The usage of every command holds none of the words."""
        text = arguments.command_line(cli.REPO_COMMANDS.keys()).format_help().lower()
        for words in WORDS:
            same(words in text, False)
