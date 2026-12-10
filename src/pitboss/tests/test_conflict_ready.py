"""A PR that conflicts with its base is one state to every command (pitboss#662).

quire#1388 (real, ``data/``) at its head 960847cfad6056ae8eb10ef951d5193935c36878,
as GitHub answered at 2026-12-10T00:50Z: its ``mergeable_state`` was ``dirty`` (a
conflict with main), its Plan checked ok by the comment of 22:58:23Z and no review of
the head. The answers are GitHub's of 2026-12-10, with what changed since put back:
the PR open and unmerged at that head, with the body of that head (written at
22:57Z) and no auto-merge, its comments those written before the next head was
pushed (00:52:28Z), its files those of its three commits, and its ticket quire#1386
open. ``check-ready`` read it as UNREVIEWED -> REVIEW and ``act`` as UPDATE_BRANCH,
so a review was dispatched on a PR the rules give a branch update.
"""

import unittest

from hamcrest import assert_that, equal_to

from pitboss import census, cli, hub, parse
from pitboss import facet_types as fc

from .cliworld import run
from .readyworld import Case, answers
from .real import read_answers

PR = read_answers("bats-lang/quire", 1388)
CONFLICT = "bats-lang/quire#1388: CONFLICT -> UPDATE_BRANCH"


def census_line(sight: fc.Sight) -> str:
    """Read quire#1388 with one sight, and say it as ``census`` does.

    Args:
        sight: what of it is looked at.

    Returns:
        Its state and the action the machine takes.
    """
    texts = hub.fetch(answers(Case(pr=PR)), PR.repo, PR.number)
    state = parse.pull(texts, PR.repo, PR.number, parse.Gates(sight=sight))
    return census.line(PR.repo, state)


class TestConflictReady(unittest.TestCase):
    """A conflict is read by ``check-ready`` as by the sweep and ``act``."""

    def test_one_state(self) -> None:
        """The whole PR and the PR as its CI reads it are one state: CONFLICT."""
        found = [census_line(fc.Sight.WHOLE), census_line(fc.Sight.WITHOUT_CI)]
        assert_that(found, equal_to([CONFLICT, CONFLICT]))

    def test_the_command_prints_the_update(self) -> None:
        """``pitboss check-ready bats-lang/quire 1388`` names the branch update.

        A conflicting PR cannot merge, so the check fails (exit 1).
        """
        printed = run(
            cli.main, "check-ready", PR.repo, str(PR.number), call=answers(Case(pr=PR))
        )
        brief = "resolve the conflict on claude/ring-lock-whole-1800619677"
        assert_that(printed, equal_to((1, f"{CONFLICT}: PR #1388: {brief}\n")))
