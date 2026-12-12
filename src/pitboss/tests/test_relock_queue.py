"""A relock lands as its base takes a PR, and its outcome says what pins-check printed.

quire#1412 (pitboss#709): quire's base keeps a merge queue, so the direct merge of a
relock that passed ``bats pins-check`` was refused (HTTP 405); and a pins-check that
failed was ``Unpinned`` with nothing said, because its NOT OK lines are on standard
output.
"""

import contextlib
import functools
import io
import unittest
from collections.abc import Mapping, Sequence

from pitboss import ambients, cli, hub
from pitboss.runner import Runner

from . import cliworld
from . import doubles as dbl
from .patterns import has, same
from .shapes import ENTRY, QUEUE_RULES

CHECKOUTS = ("--compiler", "/w/bats", "--repository", "/w/repository-prototype")
GREEN = cliworld.answers(cliworld.relock_pull())
# A base branch whose rules keep a merge queue: it refuses a direct merge.
QUEUED = {**GREEN, "rules/branches/main": QUEUE_RULES}
# A pins-check that says NOT OK on standard output and exits 1, as bats's does.
NOT_OK = "NOT OK: bats.lock: moves a version"
SAYS_NOT_OK = functools.partial(
    hub.call_program, "sh", ["-c", f"echo '{NOT_OK}'; exit 1"]
)


def run(
    argv: Sequence[str], table: Mapping[str, str], bats: Runner
) -> tuple[int, str, dbl.Writing]:
    """Run a command against a faked repository, ``git`` and ``bats``.

    Args:
        argv: the command line.
        table: what the repository answers.
        bats: the ``bats`` it runs.

    Returns:
        The exit status, what it printed and the ``gh`` it ran.
    """
    gh = cliworld.fake(runs=table)
    ambient = ambients.Ambient(
        shell=lambda line: "", bats=bats, now=lambda: cliworld.NOW
    )
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(list(argv), gh, dbl.Program(), ambient)
    return code, out.getvalue(), gh


def act(table: Mapping[str, str], bats: Runner) -> tuple[int, str, dbl.Writing]:
    """Act on the relock PR 3 with the clones its pins-check names.

    Args:
        table: what the repository answers.
        bats: the ``bats`` it runs.

    Returns:
        The exit status, what it printed and the ``gh`` it ran.
    """
    return run(["act", "o/r", "3", *CHECKOUTS], table, bats)


class TestRelockQueue(unittest.TestCase):
    """The write that lands a relock is the one its base takes."""

    def test_under_a_merge_queue_it_enqueues_after_the_check(self) -> None:
        """quire#1412: the base keeps a queue, so auto-merge is enabled, not a merge."""
        bats = dbl.Program()
        code, out, gh = act(QUEUED, bats)
        same((code, [c[0] for c in bats.ran]), (0, ["pins-check"]))
        has(out, "Done(do=<Action.MERGE_RELOCK")
        enable = ["-X", "PUT", "repos/o/r/pulls/3/ccr/auto_merge"]
        same(gh.written, [["api", *enable, "-f", "merge_method=merge"]])

    def test_a_relock_the_queue_has_waits_for_the_queue(self) -> None:
        """Once enqueued, the relock waits as any queued PR does: no second check."""
        bats = dbl.Program()
        code, out, gh = act({**QUEUED, "matching-refs": ENTRY}, bats)
        same((code, bats.ran, gh.written), (0, [], []))
        has(out, "Waiting(on=<Awaited.MERGE_QUEUE")

    def test_next_names_the_enqueue(self) -> None:
        """The brief names the write that lands it."""
        _, out, _ = run(["next", "--repo", "o/r"], QUEUED, dbl.Program())
        has(out, "MERGE_RELOCK: PR #3: a relock PR whose base keeps a merge queue")
        has(out, "enable its auto-merge when it exits 0")


class TestUnpinnedSays(unittest.TestCase):
    """A pins-check that fails is ``Unpinned`` with what it printed."""

    def test_the_outcome_carries_what_the_check_printed(self) -> None:
        """quire#1412: the NOT OK lines are on standard output; the outcome has them."""
        code, out, gh = act(GREEN, lambda args: SAYS_NOT_OK())
        same((code, gh.written), (1, []))
        has(out, "Unpinned(do=<Action.MERGE_RELOCK")
        has(out, f"said='{NOT_OK}')")
