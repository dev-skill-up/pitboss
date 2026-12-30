"""A piece of a parent that lists its steps in prose is filed (pitboss#776).

bats-lang/quire#1342 lists its four builders in a sentence, with no heading and no
numbers. ``data/bats-lang/quire/1342/issue.json`` is its real answer, open as it was
when ``file-ticket`` refused its first piece on 2026-12-30.
"""

import contextlib
import dataclasses
import io
import json
import unittest
from collections.abc import Sequence

from pitboss import cli, file_steps, splitting
from pitboss import ticket_states as ts
from pitboss.handles import Known, Ref
from pitboss.ticketed import Claim

from . import real, world
from .cliworld import clocked
from .doubles import Answering, Table
from .patterns import has, same

REPO = "bats-lang/quire"
PARENT = (real.DATA / REPO / "1342" / "issue.json").read_text()
TITLE = "e2e StarDict books are made by a bats executable, not create-stardict.js"
BODY = (
    "Step 1 of quire#1342 (split along the ticket's written builders; ...). "
    "A bats executable writes the StarDict dictionaries."
)
ROW = ("e2e/create-stardict.js is gone", "git ls-files e2e/create-stardict.js | wc -l")


def filed(*flags: str) -> tuple[int, str, Sequence[Sequence[str]]]:
    """Run ``file-ticket`` for the real piece, its parent open.

    Args:
        *flags: more of the command line.

    Returns:
        The exit status, what it printed and the writes made.
    """
    gh = Answering(
        inner=Table(answers={"issues/1342/comments": "[[]]", "1342": PARENT})
    )
    argv = ["file-ticket", REPO, "--title", TITLE, "--priority", "p2", "--body", BODY]
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main([*argv, "--done-when", *ROW, *flags], gh, gh, clocked())
    return code, out.getvalue(), gh.written


class TestTheRealPiece(unittest.TestCase):
    """The piece of quire#1342 that was refused as SPLIT."""

    def test_a_dry_run_does_not_refuse_it(self) -> None:
        """The command of the report."""
        code, out, written = filed("--dry-run")
        has(out, "Done(do=<Action.SPLIT")
        same((code, written), (0, []))

    def test_it_is_filed_with_its_own_rows(self) -> None:
        """One of the tickets filed is the piece, with its title and Done-when."""
        code, _, written = filed()
        same(code, 0)
        (own,) = [w for w in written if f"title={TITLE}" in w]
        has(" ".join(own), f"- {ROW[0]} (evidence: `{ROW[1]}`)")


ITEM = Ref(repo=REPO, number=1342)
REFUSED = ts.TicketPiece(number=0, parents=[ITEM])
# The four real pieces, quire#1623 to #1626: title, first words, Done-when command.
PIECES = [
    ("Step 1 of 4 of", TITLE, ROW[1]),
    (
        "Step 2 of 4 of",
        "e2e EPUBs, PNGs, WAVs and font obfuscation are made by bats, "
        "not create-epub.js",
        "git ls-files e2e/create-epub.js | wc -l",
    ),
    (
        "Step 3 of 4 of",
        "e2e ZIP quirks and readZip are bats, not zip-writer.js",
        "git ls-files e2e/zip-writer.js | wc -l",
    ),
    (
        "Step 4 of 4 of",
        "e2e book descriptions are data, not JavaScript",
        "git grep -l -E 'createEpub|createZip' -- 'e2e/*.js' | wc -l",
    ),
]
# What the text of the fourth says; only there does it name its files.
MORE = {PIECES[3][0]: "\n\nThe 28 `e2e/*-books.js` descriptions become data."}
FILES = "Two files: `a.js` (one, of `x.js` (old)) and `b.js`.\n\n"


def parsed(lead: str, title: str, command: str, body: str = "") -> ts.TicketState:
    """Read a piece that is not filed yet, its parent open.

    Args:
        lead: the words before the parent's address.
        title: its title.
        command: the command of its Done-when.
        body: the parent's body, quire#1342's when empty.

    Returns:
        The state.
    """
    form = dataclasses.replace(
        world.form(title, body=f"{lead} quire#1342.{MORE.get(lead, '')}"),
        done_when=[Claim(claim="it is gone", evidence=command)],
    )
    answer = json.dumps([{"number": 1342, "state": "open", "body": body}])
    known = Known(answers={ITEM: answer if body else PARENT})
    return splitting.new_ticket(form, REPO, known)


class TestListedFiles(unittest.TestCase):
    """What a sentence that lists files is read as."""

    def test_each_real_piece_is_the_step_of_its_file(self) -> None:
        """Each names one builder, whose place in the list is its step."""
        for (lead, title, command), stage in zip(PIECES, (3, 1, 2, 4)):
            with self.subTest(title):
                found = parsed(lead, title, command)
                assert isinstance(found, ts.TicketSplit)
                same((found.stage, len(found.steps)), (stage, 4))

    def test_the_steps_keep_the_words_of_the_parent(self) -> None:
        """A file and its note, nested or not; the link to the next is no part."""
        found = file_steps.listed(f"{FILES}## Done when\n\n- `a.js` and `b.js`")
        same(
            [(x.number, x.text) for x in found.values()],
            [(1, "`a.js` (one, of `x.js` (old))"), (2, "`b.js`")],
        )

    def test_a_list_the_done_when_does_not_name_is_no_plan(self) -> None:
        """A sentence that cites files, and one in a code block."""
        for text in (
            FILES,
            f"{FILES}## Done when\n\n- `a.js` is gone",
            f"```\n{FILES}```\n## Done when\n\n- `a.js` and `b.js`",
        ):
            with self.subTest(text):
                same(file_steps.listed(text), {})

    def test_what_is_no_listed_step_is_refused(self) -> None:
        """No number, a number past the list, another file, or two of the files."""
        two = "git ls-files e2e/create-epub.js e2e/zip-writer.js"
        for case in (
            ("Piece of", TITLE, ROW[1]),
            ("Step 5 of", TITLE, ROW[1]),
            ("Step 1 of", "t", "git ls-files e2e/helpers.js"),
            ("Step 1 of", TITLE, two),
        ):
            with self.subTest(case):
                same(parsed(*case), REFUSED)

    def test_a_list_of_callers_is_no_plan(self) -> None:
        """A migration is not split by its callers (#569)."""
        text = "The callers: `toc_build`, `_note_open`.\n\n## Done when\n\n"
        rows = "- `toc_build` and `_note_open` call take_text no more"
        found = parsed("Step 1 of", "toc_build", "grep toc_build", text + rows)
        same(found, REFUSED)
