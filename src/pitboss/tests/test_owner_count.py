"""The count of items paused for the owner: the one thing reported to them."""

import json
import unittest
from collections.abc import Sequence

from pitboss import any_state, census, cli, handles
from pitboss import states as s
from pitboss import ticket_states

from .cliworld import fake, run
from .doubles import Answering, Table
from .patterns import has, same

UNWORKED_P3 = "p3, never worked; only the owner raises it, skip"
ACT = ("act-ticket", "o/r", "9")
PULL = handles.Handle(
    number=1, head="x", branch="y", fixes=(handles.Ref(repo="o/r", number=2),)
)
ITEMS: Sequence[any_state.State] = [
    s.RulingOwner(pr=PULL, words="the owner decides"),
    ticket_states.Unprioritized(number=2),
    ticket_states.Unprioritized(number=3),
    s.Mergeable(pr=PULL),
    ticket_states.TicketHasPr(number=4, pull=1),
    ticket_states.LowPriority(number=5),
]
ISSUES = json.dumps(
    [
        [
            {"number": 1, "state": "open", "title": "a", "labels": []},
            {"number": 2, "state": "open", "title": "b", "labels": [{"name": "p1"}]},
        ]
    ]
)


class TestOwnerCount(unittest.TestCase):
    """The count."""

    def test_counts_the_items_that_wait_for_the_owner(self) -> None:
        """A ruling for the owner and an unlabeled ticket count; p3 and the rest not."""
        found = census.of_repos(["o/r", "o/s"], lambda name: ITEMS)
        same(found.owner, 6)
        same(census.paused_line(found), "Paused for owner: 6")
        same(
            census.paused_line(census.of_repos(["o/r"], lambda name: ITEMS[3:])),
            "Paused for owner: 0",
        )

    def test_the_command_prints_the_one_line_and_nothing_else(self) -> None:
        """The output is the count, and the usage names no other report."""
        table = Table(answers={"issues?state=open": ISSUES})
        code, out = run(cli.main, "owner-count", "o", "--repo", "o/r", call=table)
        same((code, out), (0, "Paused for owner: 1\n"))

    def test_a_p3_ticket_asks_nothing_of_the_owner(self) -> None:
        """``act-ticket`` on a p3 ticket writes nothing: no PR, no owner's comment."""
        row = {"number": 9, "state": "open", "title": "T", "labels": [{"name": "p3"}]}
        gh = Answering(inner=Table(answers={"issues/9": json.dumps([row])}))
        code, out = run(cli.main, *ACT, call=gh)
        same((code, gh.written), (1, []))
        has(out, "Refused(do=Owner(")
        has(out, f"paused=False), why='ticket #9: {UNWORKED_P3}')")

    def test_an_unreadable_answer_gives_a_count_of_nothing_and_fails(self) -> None:
        """What cannot be read is not counted, and the status says so."""
        code, out = run(
            cli.main, "owner-count", "o", "--repo", "o/r", call=fake(broken=True)
        )
        same((code, out), (1, "Paused for owner: 0\n"))
        code, out = run(cli.main, "owner-count", "o", call=Table(broken=True))
        same((code, out), (1, "Paused for owner: 0\n"))
