"""A ticket that states a dependency on open items is blocked (pitboss#559)."""

import json
import unittest
from collections.abc import Mapping

import pitboss.numbered as numbered
from pitboss import any_state, census, cli, handles, kinds, tickets
from pitboss import states as s
import pitboss.ticket_states as ticket_states
from pitboss.kinds import Tag

from .cliworld import run as run_with
from .doubles import Recording, Table
from . import patterns as pat
from .patterns import briefed, has, same, typed
from .rulings import owned, waits_on

REPO = "o/r"
TEN = handles.Ref(repo=REPO, number=10)
ELEVEN = handles.Ref(repo=REPO, number=11)
BLOCKED_ON_TEN = ticket_states.TicketBlocked(number=5, refs=[TEN])
PROSE = "a dependent still calls the old form"
LABELS = [{"name": "p1"}]
NOT_FOUND = "gh: Not Found (HTTP 404)"


def answer(state: str) -> str:
    """Make the answer for an item.

    Args:
        state: ``open`` or ``closed``.

    Returns:
        The slurped answer.
    """
    return json.dumps([{"number": 1, "state": state}])


def read(
    body: str,
    answers: Mapping[handles.Ref, str],
    over: Mapping[str, object],
) -> ticket_states.TicketState | kinds.Unparseable:
    """Read one ticket that states a dependency.

    Args:
        body: its text.
        answers: the answer for each item.
        over: fields of the issue to replace.

    Returns:
        The state of the ticket.
    """
    issue = {"number": 5, "state": "open", "title": "T", "body": body, "labels": LABELS}
    return tickets.one_ticket(
        {**issue, **over}, REPO, [], handles.Known(answers=answers)
    )


Case = tuple[str, Mapping[handles.Ref, str], Mapping[str, object]]

TAGGED: Mapping[str, tuple[Case, Tag]] = {
    "an open item blocks": (
        ("Depends on #10.", {TEN: answer("open")}, {}),
        Tag.TICKET_BLOCKED,
    ),
    "closed items make the ticket pickable": (
        ("Blocked by #10.", {TEN: answer("closed")}, {}),
        Tag.TICKET_NEEDS_PR,
    ),
    "a condition that names no item": (
        (f"Not started while {PROSE}.", {}, {}),
        Tag.TICKET_CONDITIONAL,
    ),
    "a condition is read only when no item is named": (
        (f"Depends on #10. Not started while {PROSE}.", {TEN: answer("closed")}, {}),
        Tag.TICKET_NEEDS_PR,
    ),
    "a condition of a ticket with no priority label": (
        (f"Not started while {PROSE}.", {}, {"labels": []}),
        Tag.UNPRIORITIZED,
    ),
    "no dependency, no block": (
        ("Depends on nothing.", {}, {}),
        Tag.TICKET_NEEDS_PR,
    ),
    "no priority label is known first": (
        ("Depends on #10.", {TEN: answer("open")}, {"labels": []}),
        Tag.UNPRIORITIZED,
    ),
    "a closed ticket is closed whatever it states": (
        ("Depends on #10.", {}, {"state": "closed"}),
        Tag.TICKET_CLOSED,
    ),
}
REFUSED: Mapping[str, tuple[Case, str]] = {
    "an item of an unknown state": (
        ("Depends on #10.", {TEN: answer("odd")}, {}),
        "state",
    ),
    "an item that was not read": (("Depends on #10.", {}, {}), "blockers"),
}


class TestParsed(unittest.TestCase):
    """The state of a ticket that states a dependency."""

    def test_each_ticket_is_in_one_state(self) -> None:
        """What the ticket states, and what is read of its items, name its state."""
        for name, (case, tag) in TAGGED.items():
            with self.subTest(name):
                typed(read(*case), tag)

    def test_a_ticket_that_cannot_be_read_names_why(self) -> None:
        """A ticket with an item that cannot be classified is unparseable."""
        for name, (case, field) in REFUSED.items():
            with self.subTest(name):
                pat.why_is(read(*case), kinds.Source.ISSUE, field)

    def test_it_waits_for_the_open_items_only(self) -> None:
        """The ticket is blocked on the items that are open, and no others."""
        answers = {TEN: answer("open"), ELEVEN: answer("closed")}
        found = read("Depends on #10 and #11.", answers, {})
        same(found, BLOCKED_ON_TEN)

    def test_one_ticket_reads_its_own_answers(self) -> None:
        """The read of one ticket by number is blocked the same way."""
        issue = {"number": 5, "state": "open", "body": "Depends on #10."}
        text = json.dumps([{**issue, "title": "T", "labels": LABELS}])
        asked = handles.Ref(repo=REPO, number=5)
        found = tickets.issue(
            text, asked, [], handles.Known(answers={TEN: answer("open")})
        )
        same(found, BLOCKED_ON_TEN)


class TestWanted(unittest.TestCase):
    """The items the tickets of a list wait for, which the edge reads."""

    def test_each_item_is_listed_once(self) -> None:
        """Two tickets that wait for one item list it once."""
        rows = [
            {"number": 1, "body": "Depends on #10 and #11."},
            {"number": 2, "body": "Blocked by #10."},
            {"number": 3, "body": "A PR.", "pull_request": {}},
            {"number": 4, "body": None},
        ]
        found = tickets.wanted_by(json.dumps([rows]), REPO)
        same(found, [TEN, ELEVEN])

    def test_what_cannot_be_read_waits_for_nothing(self) -> None:
        """A list that is no list of issues, or a body that is no text, names none."""
        for text in ("x", '[[{"body": 5}]]'):
            with self.subTest(text):
                same(tickets.wanted_by(text, REPO), [])


class TestStates(unittest.TestCase):
    """The machine, the brief and the number of a blocked ticket."""

    def test_the_machine_reports_it(self) -> None:
        """A blocked ticket is reported, and so is never picked."""
        found = BLOCKED_ON_TEN
        waits_on(found, kinds.Awaited.ITEMS)

    def test_the_brief_says_the_condition(self) -> None:
        """The brief of a condition with no item says its words."""
        found = ticket_states.TicketConditional(number=5, conditions=["a", "b"])
        owned(found)
        briefed(found, "ticket #5: wait until a; b")

    def test_the_brief_names_the_items(self) -> None:
        """The brief says what the ticket waits for."""
        found = ticket_states.TicketBlocked(number=5, refs=[TEN, ELEVEN])
        briefed(found, "ticket #5: cannot be worked on until o/r#10, o/r#11")

    def test_the_census_names_its_number(self) -> None:
        """The census says which ticket it is."""
        same(numbered.number_of(BLOCKED_ON_TEN), 5)


def issues_table(item: str) -> Recording:
    """A ``gh`` with two tickets, one that waits for two items.

    Args:
        item: what it says of the first item, which is the one open or unreadable.

    Returns:
        The runner.
    """
    base = {"state": "open", "labels": LABELS}
    rows = [
        {**base, "number": 9, "title": "V", "body": "Depends on #10, #11."},
        {**base, "number": 12, "title": "W", "body": "Blocked by #11."},
    ]
    return Table(
        answers={
            "pulls?state=open": "[]",
            "issues?state=open": json.dumps([rows]),
            "issues/9": json.dumps([rows[0]]),
            "issues/10": item,
            "issues/11": answer("closed"),
        }
    )


class TestCommands(unittest.TestCase):
    """The commands read the items a ticket waits for."""

    def test_the_census_counts_the_blocked_and_the_unparseable(self) -> None:
        """The census ends with the count of each."""
        code, out = run_with(
            cli.main, "census", "o", "--repo", REPO, call=issues_table(answer("open"))
        )
        same(code, 0)
        has(out, "o/r#9: TICKET_BLOCKED -> WAIT")
        has(out, "o/r#12: TICKET_NEEDS_PR -> PR_CREATE")
        same(out.splitlines()[-2:], ["Blocked: 1", "Unparseable: 0"])

    def test_the_census_fails_for_an_item_that_cannot_be_read(self) -> None:
        """An item that is not there makes the ticket unparseable."""
        call = issues_table(NOT_FOUND)
        code, out = run_with(cli.main, "census", "o", "--repo", REPO, call=call)
        same(code, 1)
        has(out, "o/r#9: Unparseable(source=ISSUE, field=json")
        same(out.splitlines()[-2:], ["Blocked: 0", "Unparseable: 1"])

    def test_next_says_what_a_blocked_ticket_waits_for(self) -> None:
        """The brief of the ticket is in the listing."""
        _, out = run_with(cli.main, "next", REPO, call=issues_table(answer("open")))
        has(out, "WAIT: ticket #9: cannot be worked on until o/r#10")
        has(out, "PR_CREATE: ticket #12: open a PR for W")

    def test_act_on_a_blocked_ticket_only_reports(self) -> None:
        """No PR is opened for a ticket that waits."""
        call = issues_table(answer("open"))
        code, out = run_with(cli.main, "act-ticket", REPO, "9", call=call)
        same(code, 0)
        has(out, "cannot be worked on until o/r#10")
        same(any("pulls" in c[-1] and "-X" in c for c in call.calls), False)

    def test_the_census_counts_a_pr_and_a_ticket_that_wait(self) -> None:
        """Both kinds of state that wait are counted as blocked."""
        states: list[any_state.State] = [
            s.Blocked(pr=pat.world_pr(), on=[TEN]),
            ticket_states.TicketBlocked(number=5, refs=[ELEVEN]),
            ticket_states.TicketHasPr(number=6, pull=3),
            ticket_states.TicketConditional(number=7, conditions=[PROSE]),
        ]
        found = census.of_repos([REPO], lambda name: states)
        same(found.blocked, 2)
        same(census.totals(found), ["Conditional: 1", "Blocked: 2", "Unparseable: 0"])
