"""A piece of a parent that lists its steps in prose is filed (pitboss#776).

bats-lang/quire#1342 lists its four builders in a sentence, with no heading and no
numbers. ``data/bats-lang/quire/1342/issue.json`` is its real answer, open as it was
when ``file-ticket`` refused its first piece on 2026-12-30.
"""

import contextlib
import io
import unittest
from collections.abc import Sequence

from pitboss import cli

from . import real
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
