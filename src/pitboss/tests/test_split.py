"""A ticket that is a piece of an open ticket is refused, not filed (#569).

A ticket that is a numbered step an open parent lists is the parent broken along
its steps (#611).
"""

import contextlib
import io
import json
import unittest
from collections.abc import Sequence

from pitboss import briefs, census, cli, filing, outcomes, splitting
from pitboss.handles import Known, Ref
from pitboss.tickets import one_ticket, wanted_by
import pitboss.ticket_states as ticket_states
from pitboss import kinds
from pitboss.kinds import Action as Verb, Tag

from . import world
from .cliworld import clocked
from .doubles import Answering, Spy, Table
from .patterns import briefed, has, same, typed
from .rulings import owned

REPO = "o/r"
ONE = Ref(repo=REPO, number=1)
SPLIT = ticket_states.TicketPiece(number=5, parents=[ONE])
PIECE = "Piece of o/r#1"


ANSWERS = {
    "open": '[{"number": 1, "state": "open"}]',
    "closed": '[{"number": 1, "state": "closed"}]',
}


def read(body: str, state: str) -> ticket_states.TicketState | kinds.Unparseable:
    """Read a ticket whose item 1 is in a state.

    Args:
        body: its text.
        state: the state of item 1.

    Returns:
        The state of the ticket.
    """
    labels = [{"name": "p1"}]
    row = {"number": 5, "state": "open", "title": "T", "body": body, "labels": labels}
    found = one_ticket(row, REPO, [], Known(answers={ONE: ANSWERS[state]}))
    assert found is not None
    return found


def filed(body: str, state: str, *flags: str) -> tuple[int, str, Sequence[object]]:
    """Run ``file-ticket`` against a repository whose item 1 is in a state.

    Args:
        body: the text of the ticket.
        state: the state of item 1.
        *flags: more of the command line.

    Returns:
        The exit status, what it printed and the writes made.
    """
    gh = Answering(inner=Table(answers={"issues/1": ANSWERS[state]}))
    argv = ["file-ticket", REPO, "--title", "t", "--priority", "p1", "--body", body]
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main([*argv, *flags], gh, gh, clocked())
    return code, out.getvalue(), gh.written


class TestParsed(unittest.TestCase):
    """What a ticket says it is a piece of."""

    def test_each_wording_names_its_parents(self) -> None:
        """A piece, a step or a part of an item, in this repository or another."""
        other = [Ref(repo="x/y", number=n) for n in (2, 3)]
        cases = [
            (PIECE, [ONE]),
            ("Step of #1.", [ONE]),
            ("intro\n\nPart of x/y#2 and #3", other),
            ("Nothing like it", []),
        ]
        for text, parents in cases:
            with self.subTest(text):
                same(list(splitting.parents(text, REPO)), parents)

    def test_a_piece_of_an_open_item_is_split(self) -> None:
        """The ticket is a state of its own carrying the parent."""
        same(read(PIECE, "open"), SPLIT)

    def test_a_piece_of_a_closed_item_is_pickable(self) -> None:
        """Nothing is left to fold into."""
        typed(read(PIECE, "closed"), Tag.TICKET_NEEDS_PR)

    def test_the_machine_leaves_it_to_the_owner(self) -> None:
        """The rule reads the tag only; no action works a piece."""
        owned(SPLIT)
        has(census.line(REPO, SPLIT), "TICKET_PIECE -> OWNER")

    def test_the_brief_says_to_fold_it(self) -> None:
        """The brief names the parent."""
        briefed(SPLIT, "ticket #5: SPLIT: a piece of o/r#1; fold it into the parent")

    def test_a_list_reads_its_parents(self) -> None:
        """The parents of the tickets of a list are read like what they wait for."""
        text = json.dumps([[{"number": 5, "body": PIECE}]])
        same(list(wanted_by(text, REPO)), [ONE])


class TestFiling(unittest.TestCase):
    """The filing of a piece."""

    def test_a_piece_of_an_open_item_files_nothing(self) -> None:
        """It exits non-zero, says SPLIT and the parent, and writes nothing."""
        code, out, written = filed(PIECE, "open")
        same((code, written), (1, []))
        has(out, "SPLIT: a piece of o/r#1")

    def test_a_dry_run_says_the_same(self) -> None:
        """The dry run of a piece."""
        code, out, _ = filed(PIECE, "open", "--dry-run")
        same(code, 1)
        has(out, "SPLIT")

    def test_a_piece_of_a_closed_item_is_filed(self) -> None:
        """It writes."""
        code, _, written = filed(PIECE, "closed")
        same((code, len(written)), (0, 1))

    def test_a_dry_run_writes_nothing(self) -> None:
        """A ticket that is no piece is kept by the dry run, not written."""
        code, out, written = filed("plain", "open", "--dry-run")
        same((code, written), (0, []))
        has(out, "Done")

    def test_the_action_refuses_what_is_no_new_ticket(self) -> None:
        """The action writes nothing for a split."""
        spy = Spy()
        piece = ticket_states.TicketPiece(number=0, parents=[ONE])
        out = filing.file_ticket(piece, spy)
        same(out, outcomes.Refused(do=Verb.FILE_TICKET, why=briefs.brief(piece)))
        same(spy.recorded, [])
        typed(splitting.new_ticket(world.form("T"), REPO, Known()), Tag.TICKET_NEEDS_PR)
