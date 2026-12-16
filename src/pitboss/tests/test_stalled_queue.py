"""A red required check at the head and a base behind: not queued (pitboss#716).

GitHub's merge queue does not take a PR whose required check failed at its head
(pitboss#660), so the queue does not bring its branch up to date either: a PR behind
its base is stalled there, and its branch is updated, which makes a new head.
quire#1461 at 21:44Z: approved, ``android / build-android`` failed at its head,
``mergeable_state`` behind, auto-merge on, no queue branch of it; it was read QUEUED
and told to wait. quire#1432 and #1381: the same with auto-merge off, read
QUEUEABLE. Each case is quire#1375's real answers (``data/``, the same repository,
rules and approval) with the facts of those PRs.
"""

import dataclasses
import unittest

from hamcrest import assert_that, equal_to

from pitboss import any_state, hub, machine, parse
from pitboss import facet_types as fc

from .doubles import Answering, Table
from .readyworld import GREEN_RUNS, Case, Runs, table_of
from .real import read_answers, unmarked
from .shapes import ENTRY

PR = unmarked(read_answers("bats-lang/quire", 1375))
# quire#1461's head: its required ``android / build-android`` failed.
BUILD_RED: Runs = (
    ("check", "completed", "success"),
    ("android / build-android", "completed", "failure"),
    ("android / smoke-test", "completed", "success"),
    ("plan", "completed", "success"),
    ("check-ready", "completed", "success"),
)
OPEN = {"state": "open", "merged": False, "merged_at": None}
# What GitHub answers in a PR's ``auto_merge`` once it is enabled.
AUTO_MERGE = {"enabled_by": {"login": "moshez"}, "merge_method": "merge"}
GREEN: Runs = (*GREEN_RUNS, ("check-ready", "completed", "success"))
BEHIND = {**OPEN, "mergeable_state": "behind"}
GREEN_BOUND = Case(pr=PR, pull={**BEHIND, "auto_merge": AUTO_MERGE}, checks=GREEN)
GREEN_UNBOUND = Case(pr=PR, pull={**BEHIND, "auto_merge": None}, checks=GREEN)
BOUND = dataclasses.replace(GREEN_BOUND, checks=BUILD_RED)
UNBOUND = dataclasses.replace(GREEN_UNBOUND, checks=BUILD_RED)
UPDATE = ("BEHIND", "UPDATE_BRANCH")


def read(case: Case, sight: fc.Sight, queue: str = "[[]]") -> any_state.State:
    """Read quire#1375 with the case's facts.

    Args:
        case: the PR, its changes and the check runs of its head.
        sight: what of it is looked at: ``act``'s or ``check-ready``'s.
        queue: its merge queue branches.

    Returns:
        Its state.
    """
    table = {**table_of(case), "matching-refs": queue}
    texts = hub.fetch(Answering(inner=Table(answers=table)), PR.repo, PR.number)
    return parse.pull(texts, PR.repo, PR.number, parse.Gates(sight=sight))


def said(case: Case, sight: fc.Sight, queue: str = "[[]]") -> tuple[str, str]:
    """Say what quire#1375 with the case's facts is, and what the machine does.

    Args:
        case: the PR, its changes and the check runs of its head.
        sight: what of it is looked at.
        queue: its merge queue branches.

    Returns:
        The name of its tag and of the action.
    """
    state = read(case, sight, queue)
    return state.tag.name, machine.next_rule(state).do.name


class TestStalledQueue(unittest.TestCase):
    """A failed required check with the base behind updates the branch."""

    def test_quire_1461(self) -> None:
        """Auto-merge on, no queue branch: BEHIND to ``check-ready`` and to act."""
        found = [said(BOUND, sight) for sight in fc.Sight]
        assert_that(found, equal_to([UPDATE, UPDATE]))

    def test_quire_1432(self) -> None:
        """Auto-merge off: BEHIND, not QUEUEABLE, read either way."""
        found = [said(UNBOUND, sight) for sight in fc.Sight]
        assert_that(found, equal_to([UPDATE, UPDATE]))

    def test_the_queue_keeps_what_it_takes(self) -> None:
        """Green and behind, or in the queue: the queue brings it up to date."""
        found = [
            said(GREEN_BOUND, fc.Sight.WITHOUT_CI),
            said(GREEN_UNBOUND, fc.Sight.WITHOUT_CI),
            said(BOUND, fc.Sight.WITHOUT_CI, ENTRY),
            said(BOUND, fc.Sight.WHOLE, ENTRY),
        ]
        expected = [
            ("QUEUED", "WAIT"),
            ("QUEUEABLE", "ENQUEUE"),
            ("QUEUED", "WAIT"),
            ("CHECK_RED", "PUSH"),
        ]
        assert_that(found, equal_to(expected))

    def test_check_ready_fails_it(self) -> None:
        """``check-ready`` exits 1 on it: it may not merge as it is."""
        state = read(BOUND, fc.Sight.WITHOUT_CI)
        assert_that(machine.merge_ready(state), equal_to(False))
