"""``next`` and ``act-ticket`` open no PR for bats-lang/bats#716 (pitboss#634).

The data is bats#716 reopened after its fix merged (``real.REOPENED_TICKET``).
These tests name only what was there before the fix, so they run on the parse
that read the ticket as one to open a PR for.
"""

import unittest

from pitboss import cli

from .cliworld import issues, run as run_with
from .doubles import Table
from .patterns import has, same
from . import real

REPO = "bats-lang/bats"
# A ``gh`` of bats with bats#716 open again and no open PR; the timeline is asked
# for before the issue it is a path of.
ANSWERS = {
    "pulls?state=open": "[]",
    "issues?state=open": issues(real.REOPENED_ROW),
    "issues/716/timeline": real.REOPENED_TIMELINE,
    "issues/716": real.REOPENED_ISSUE,
}


ACT = ("act-ticket", REPO, "716")


class TestCommands(unittest.TestCase):
    """``next`` and ``act-ticket`` open no PR for bats#716."""

    def test_next_skips_it(self) -> None:
        """``next`` says the owner's, not PR_CREATE."""
        _, out = run_with(cli.main, "next", "--repo", REPO, call=Table(answers=ANSWERS))
        same("PR_CREATE" in out, False)
        has(out, "OWNER: ticket #716: reopened after bats-lang/bats#717 merged;")

    def test_act_ticket_opens_no_pr(self) -> None:
        """``act-ticket`` reads the timeline and only notes the owner's ruling."""
        call = Table(answers=ANSWERS)
        done = run_with(cli.main, *ACT, call=call)
        same(done, (0, "Done(do=<Action.IMPOSSIBLE: 26>)\n"))
        has(" ".join(c[-1] for c in call.calls), "issues/716/timeline")
        writes = [c[3] for c in call.calls if "-X" in c]
        same(writes, [f"repos/{REPO}/issues/716/comments"])
