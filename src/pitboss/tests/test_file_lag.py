"""A new ticket is read back by the number GitHub answered with (pitboss#570)."""

import contextlib
import io
import unittest
from collections.abc import Sequence

from pitboss import cli

from .doubles import Table
from .patterns import has, same


def filed_with_a_lagging_list() -> tuple[int, str, Sequence[Sequence[str]]]:
    """File a ticket where the list of issues lags the create.

    Returns:
        The exit status, what it printed and what was asked of ``gh``.
    """
    gh = Table(
        answers={
            "labels[]=p1": '{"number": 570}',
            "issues/570": '{"number": 570, "title": "New"}',
        }
    )
    out = io.StringIO()
    argv = ["file-ticket", "o/r", "--title", "New", "--priority", "p1"]
    with contextlib.redirect_stdout(out):
        code = cli.main(argv, gh, gh)
    return code, out.getvalue(), gh.calls


class TestFileTicketLag(unittest.TestCase):
    """The list of issues does not show the new ticket yet; the issue itself does."""

    def test_file_ticket_lag_exits_0_and_prints_the_number(self) -> None:
        """Exit 0, and the number is said."""
        code, out, _ = filed_with_a_lagging_list()
        same(code, 0)
        has(out, "number=570")

    def test_file_ticket_lag_never_reads_the_list(self) -> None:
        """The read-back is of the one issue, not of a list that lags."""
        _, _, calls = filed_with_a_lagging_list()
        same([c for c in calls if "labels=" in c[-1]], [])
        same(calls[-1][-1], "repos/o/r/issues/570")
