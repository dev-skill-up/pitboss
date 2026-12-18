"""file-ticket prints no number and reads nothing after the create (pitboss#579)."""

import contextlib
import io
import unittest
from collections.abc import Sequence

from pitboss import cli

from .cliworld import clocked
from .doubles import Table
from .patterns import same


def filed() -> tuple[int, str, Sequence[Sequence[str]]]:
    """File a ticket where GitHub answers the create with a number.

    Returns:
        The exit status, what it printed and what was asked of ``gh``.
    """
    gh = Table(answers={"labels[]=p1": '{"number": 570}'})
    out = io.StringIO()
    argv = ["file-ticket", "o/r", "--title", "New", "--priority", "p1"]
    with contextlib.redirect_stdout(out):
        code = cli.main(argv, gh, gh, clocked())
    return code, out.getvalue(), gh.calls


class TestFileTicket(unittest.TestCase):
    """The answer of the create is not read."""

    def test_file_ticket_exits_0_and_prints_no_number(self) -> None:
        """Exit 0, and the answer's number is not said."""
        code, out, _ = filed()
        same(code, 0)
        same("570" in out, False)

    def test_file_ticket_reads_nothing_after_the_create(self) -> None:
        """The create is the last call: no issue and no list is read."""
        _, _, calls = filed()
        same("labels[]=p1" in calls[-1], True)
