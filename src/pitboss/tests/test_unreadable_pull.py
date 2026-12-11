"""An unreadable PR holds only the tickets it names (pitboss#704)."""

import json
import unittest
from collections.abc import Mapping

from pitboss import cli

from . import world
from .cliworld import ISSUES, fake
from .cliworld import run_next as run_next_with
from .patterns import has, same

MISSING = "gh: repos/o/r/issues/99: Not Found (HTTP 404)"


def listed(body: str) -> str:
    """Make the open PRs answer: PR 3, with its body.

    Args:
        body: what PR 3 says.

    Returns:
        The slurped list.
    """
    return json.dumps([[{"number": 3, "body": body}]])


def unreadable(body: str) -> Mapping[str, str]:
    """Make the answers of a PR 3 that names the missing issue 99.

    Args:
        body: what PR 3 says.

    Returns:
        The answers by the path they are asked for.
    """
    return {
        "pulls?state=open": listed(body),
        "issues/99": MISSING,
        "pulls/3": world.pull(body=body),
    }


def next_over(body: str) -> str:
    """Run ``next`` over tickets 7 and 8 and a PR 3 that names issue 99.

    Args:
        body: what PR 3 says.

    Returns:
        What it printed.
    """
    code, out = run_next_with(cli.main, fake(runs=unreadable(body)))
    same(code, 0)
    return out


class TestUnreadablePull(unittest.TestCase):
    """One unreadable PR and two tickets."""

    def test_the_tickets_it_does_not_name_keep_their_actions(self) -> None:
        """Tickets 7 and 8 are not fixed by PR 3: each is its own state."""
        out = next_over("Fixes #99\n")
        has(out, "READ_REFUSED: #3: gh refused to read repos/o/r/issues/99")
        has(out, "PR_CREATE: ticket #7")
        has(out, "PR_CREATE: ticket #8")
        same("FILE_BUG" in out, False)

    def test_the_ticket_it_names_is_held(self) -> None:
        """Ticket 7, which PR 3 says it fixes, waits for PR 3; ticket 8 does not."""
        out = next_over("Fixes #7\nFixes #99\n")
        has(out, "READ_REFUSED: #3: gh refused to read repos/o/r/issues/99")
        has(out, "WAIT: ticket #7: wait for PR #3")
        has(out, "PR_CREATE: ticket #8")

    def test_a_list_it_cannot_read_holds_every_ticket(self) -> None:
        """A list of PRs that is no list: no ticket can be said to have none."""
        runs = {"pulls?state=open": "x", "issues?state=open": ISSUES}
        _, out = run_next_with(cli.main, fake(runs=runs))
        has(out, "FILE_BUG: #7")
        has(out, "FILE_BUG: #8")
