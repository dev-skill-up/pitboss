"""A PR the merge queue has is QUEUED, whatever ``auto_merge`` says (pitboss#596).

GitHub answers ``auto_merge`` null for a PR the queue took at once; the queue's
branch of the PR is what says it is in the queue (keyword: merge-queue-entry).
quire#1367 is as GitHub answered it on 2026-12-09 at 08:50Z (``real.py``), in the
queue with ``auto_merge`` null.
"""

import dataclasses
import json
import unittest

from pitboss import based, cli, kinds, parse
from pitboss.kinds import Tag
from pitboss.pulls import Base

from . import world
from .cliworld import fake, run
from .doubles import Table
from .patterns import has, same, typed
from .real import read_answers
from .shapes import ENTRY, QUEUE_RULES as RULES, parse_texts


def with_queue(queue: str) -> parse.Texts:
    """The texts of a green, approved PR 3 under a merge queue rule.

    Args:
        queue: its merge queue branches.

    Returns:
        The texts.
    """
    return dataclasses.replace(world.pull_texts(), base=Base(rules=RULES, queue=queue))


class TestQueueEntry(unittest.TestCase):
    """The parser reads the queue's branch of the PR."""

    def test_an_entry_with_auto_merge_null_is_queued(self) -> None:
        """A queue branch and ``auto_merge`` null: QUEUED."""
        typed(parse_texts(with_queue(ENTRY)), Tag.QUEUED)

    def test_no_entry_and_auto_merge_null_is_queueable(self) -> None:
        """No queue branch and ``auto_merge`` null: still to be enqueued."""
        typed(parse_texts(with_queue(json.dumps([[]]))), Tag.QUEUEABLE)

    def test_a_branch_that_is_no_ref_is_unparseable(self) -> None:
        """A queue answer whose row has no ``ref`` names the source."""
        no_ref = json.dumps([[{"object": {}}]])
        same(world.why(parse_texts(with_queue(no_ref))), (kinds.Source.QUEUE, "ref"))

    def test_next_says_wait_not_enqueue(self) -> None:
        """``pitboss next`` on PR 3 in the queue prints the wait, not ENQUEUE."""
        call = fake(runs={"rules/branches": RULES, "matching-refs": ENTRY})
        _, out = run(cli.main, "next", "o/r", "3", call=call)
        has(out, "WAIT: PR #3: in the merge queue or bound for it; wait for the queue")
        same("ENQUEUE" in out, False)


# The checks quire#1367's base requires.
REQUIRED = ("check", "android / build-android", "android / smoke-test", "check-ready")


def quire_1367(*green: str) -> object:
    """quire#1367 read as the edge reads it, some checks green at its head.

    Args:
        *green: the names of the green checks.

    Returns:
        Its state.
    """
    pr = read_answers("bats-lang/quire", 1367)
    fake_gh = Table(
        answers={
            "pulls/1367/files": pr.answers["files"],
            "issues/1367/comments": pr.answers["comments"],
            "issues/1353": pr.tickets[1353],
            "check-runs": world.checks(*[(n, "completed", "success") for n in green]),
            "/status": pr.answers["status"],
            "rules/branches": pr.answers["rules"],
            "matching-refs": pr.answers["queue"],
            "pulls/1367": pr.answers["pull"],
        }
    )
    return cli.read_pull(fake_gh, pr.repo, pr.number, parse.Gates())


class TestQuire1367(unittest.TestCase):
    """quire#1367 in the merge queue, ``auto_merge`` null, read as the edge reads it."""

    def test_it_is_queued(self) -> None:
        """Its required checks green: its state is QUEUED, not QUEUEABLE."""
        typed(quire_1367(*REQUIRED), Tag.QUEUED)

    def test_a_missing_check_comes_before_the_queue(self) -> None:
        """Its queue branch there and check-ready with no run: RECHECK_MISSING."""
        typed(quire_1367(*REQUIRED[:-1]), Tag.RECHECK_MISSING)


class TestTheRead(unittest.TestCase):
    """The edge asks for the PR's queue branches on its base."""

    def test_the_path(self) -> None:
        """The path names the base and the PR, ending in a dash."""
        gh = Table(answers={"matching-refs": ENTRY})
        same(based.read(gh, "o/r", 13, world.pull()).queue, ENTRY)
        prefix = "repos/o/r/git/matching-refs/heads/gh-readonly-queue/main/pr-13-"
        same(gh.calls[-1][-1], prefix)

    def test_no_base_no_read(self) -> None:
        """A PR whose base cannot be read asks for nothing."""
        gh = Table()
        same((based.read(gh, "o/r", 13, "[]"), gh.calls), (Base(), []))
