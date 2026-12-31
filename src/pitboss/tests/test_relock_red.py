"""A relock whose required check failed is a state of its own (pitboss#702).

process#143, the daily relock's PR, read ``RELOCK -> MERGE_RELOCK`` in
``check-ready`` with its ``check / check`` failed: ``check-ready`` did not read the
failure, so it told the agent to merge a PR that cannot merge. xml-tree#77, a real
relock (``real.py``), is the case here with its one required check failed.
"""

import unittest

from hamcrest import assert_that, equal_to, starts_with

from pitboss import cli
from .views import View

from .cliworld import run
from .readyworld import Case, answers, read_as
from .real import read_answers

RED = Case(
    pr=read_answers("bats-lang/xml-tree", 77),
    checks=(("check / check", "completed", "failure"),),
)


class TestRelockRed(unittest.TestCase):
    """``check-ready``, ``act`` and ``next`` read a red relock as ``RELOCK_RED``."""

    def test_check_ready_is_not_ready_and_names_the_check(self) -> None:
        """It exits 1 and names the failed check; it asks for no merge.

        It prints ``act``'s line (keyword: one-parse): the red relock waited past
        the time it may, so it is overdue.
        """
        line = (
            "bats-lang/xml-tree#77: OVERDUE -> STALLED: PR #77: a relock PR whose "
            "checks failed: check / check; its next relock replaces its head; it "
            "waited on NEW_HEAD for "
        )
        code, out = run(cli.main, "check-ready", RED.pr.repo, "77", call=answers(RED))
        assert_that((code, out), equal_to((1, out)))
        assert_that(out, starts_with(line))

    def test_both_sights_name_the_same_state(self) -> None:
        """Read whole, as ``act`` and ``next`` do, it is the same state."""
        found = [read_as(RED, sight) for sight in View]
        assert_that(found, equal_to(["RELOCK_RED", "RELOCK_RED"]))

    def test_a_green_relock_is_still_merged(self) -> None:
        """With its check green, the same PR is the relock to merge."""
        green = Case(pr=RED.pr, checks=(("check / check", "completed", "success"),))
        assert_that(read_as(green, View.VERDICT), equal_to("RELOCK"))

    def test_a_merged_relock_has_no_action(self) -> None:
        """Merged, as GitHub answers now, it is done (pitboss#711).

        bats-lang/bridge#322 read ``RELOCK -> MERGE_RELOCK`` six hours after it
        merged, and ``act`` ran its pins-check.
        """
        checks = (("check / check", "completed", "success"),)
        ended = Case(pr=RED.pr, pull={"state": "closed", "merged": True}, checks=checks)
        line = (
            "bats-lang/xml-tree#77: PULL_MERGED -> NONE: PR #77: merged, nothing to do"
        )
        said = "Nothing(brief='PR #77: merged, nothing to do')"
        for command, printed in (("check-ready", (1, line)), ("act", (0, said))):
            with self.subTest(command):
                argv = (command, RED.pr.repo, "77")
                code, out = run(cli.main, *argv, call=answers(ended))
                assert_that((code, out.strip()), equal_to(printed))
