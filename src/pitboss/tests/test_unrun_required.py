"""A required check a draft's run skipped has not run once the PR is ready (#749).

A workflow that runs no job for a draft leaves each of its jobs skipped at the head.
GitHub counts a skipped required check as passed, so from the moment the draft is
marked ready until its new run is there nothing says that no check ran. A job that
a run which did run skips on purpose shares its check suite with a job that ran.
"""

import json
import unittest
from collections.abc import Mapping

from pitboss import cli, parse
from pitboss.kinds import Tag

from . import patterns as pat
from . import world
from .cliworld import fake, run_next
from .listed_runs import PASSED, RUNNING, SKIPPED, listed
from .patterns import same, slurp_rows, typed

AT = "2026-12-27T13:13:23Z 2026-12-27T13:13:23Z"
LATER = "2026-12-27T13:58:14Z 2026-12-27T14:29:44Z"
LINT = listed((161158729748, 140913623327), "text-lint / lint", PASSED, LATER)
# bats-lang/bats#811 at 09dc5a7a from 13:58:09Z, when it was marked ready, to
# 13:58:11Z: run 52113846965 of its check is the draft's, each job skipped.
DRAFT_RUN = (
    listed((161142778923, 140899536601), "setup-action", SKIPPED, AT),
    listed((161142780246, 140899536601), "check", SKIPPED, AT),
    listed((161142820588, 140899536601), "plan", SKIPPED, AT),
    listed((161142823097, 140899536601), "build", SKIPPED, AT),
    listed((161142841669, 140899536601), "affected", SKIPPED, AT),
)
WINDOW = slurp_rows("check_runs", LINT, *DRAFT_RUN)
AFFECTED = listed((161159701448, 140914484603), "affected", PASSED, LATER)
# The same head once run 52119138828, the ready PR's, passed.
READY_RUN = (
    AFFECTED,
    listed((161171925788, 140914484603), "check", PASSED, LATER),
)
# A run of the ready PR whose change needs no check: check.yml of bats skips it.
INERT_RUN = (
    AFFECTED,
    listed((161171925788, 140914484603), "check", SKIPPED, LATER),
)
RULES = pat.requiring("check")


def followed(*newer: Mapping[str, object]) -> str:
    """The check runs of bats#811's head once a run follows the draft's.

    Args:
        *newer: the jobs of the newer run.

    Returns:
        The slurped answer.
    """
    return slurp_rows("check_runs", LINT, *DRAFT_RUN, *newer)


def ready(checks: str, rules: str = RULES) -> object:
    """Read an approved PR that is no draft.

    Args:
        checks: the check runs of its head.
        rules: the rules of its base.

    Returns:
        Its state.
    """
    return pat.state(checks=checks, rules=rules)


class TestTheDraftsRun(unittest.TestCase):
    """The newest run of the required check is the draft's, every job skipped."""

    def test_a_ready_pr_waits_for_the_check(self) -> None:
        """bats#811 in the two seconds: CHECKS_PENDING on ``check``."""
        found = ready(WINDOW)
        typed(found, Tag.CHECKS_PENDING)
        same(getattr(found, "pending"), ["check"])

    def test_next_waits(self) -> None:
        """``pitboss next`` prints the wait, not MERGE."""
        answers = {"check-runs": WINDOW, "rules/branches": RULES}
        printed = run_next(cli.main, fake(runs=answers))[1]
        lines = [x for x in printed.splitlines() if "PR #3: " in x]
        same(lines, ["none o/r WAIT: PR #3: wait for the checks check"])

    def test_a_skipped_check_ready_has_not_run(self) -> None:
        """A required ``check-ready`` the draft's run skipped is read as absent."""
        own = listed((5, 2), "check-ready", SKIPPED, AT)
        found = ready(slurp_rows("check_runs", LINT, own), pat.requiring("check-ready"))
        typed(found, Tag.CHECKS_PENDING)
        same(getattr(found, "pending"), ["check-ready"])

    def test_the_verdict_of_check_ready_stands(self) -> None:
        """``check-ready`` passes, as while a check runs: the check holds the merge."""
        texts = world.pull_texts(checks=WINDOW, rules=RULES)
        found = parse.watched(texts, "o/r", 3, parse.Gates())
        same((getattr(found.state, "tag"), found.ready), (Tag.CHECKS_PENDING, True))


class TestAsBefore(unittest.TestCase):
    """What a skipped run says elsewhere does not change."""

    def test_the_ready_run_replaces_it(self) -> None:
        """bats#811 after its new run passed: MERGEABLE."""
        typed(ready(followed(*READY_RUN)), Tag.MERGEABLE)

    def test_the_ready_run_going(self) -> None:
        """The new run has reached its first job alone: CHECKS_PENDING."""
        first = listed((161159701448, 140914484603), "affected", RUNNING, LATER)
        typed(ready(followed(first)), Tag.CHECKS_PENDING)

    def test_a_check_skipped_on_purpose_passed(self) -> None:
        """A run that ran a job and skipped the check on purpose: MERGEABLE."""
        typed(ready(followed(*INERT_RUN)), Tag.MERGEABLE)

    def test_a_check_not_required_is_not_waited_for(self) -> None:
        """A skipped run of a check no rule requires holds nothing."""
        typed(ready(WINDOW, json.dumps([[]])), Tag.MERGEABLE)

    def test_the_draft_is_undrafted(self) -> None:
        """The draft itself does not wait for a run only the ready PR gets."""
        found = pat.state(checks=WINDOW, rules=RULES, draft=True)
        typed(found, Tag.DRAFT_APPROVED)
