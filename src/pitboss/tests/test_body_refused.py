"""A red lint of the PR's body is one state to every command (pitboss#681).

bats-lang/repository-prototype#802 and #776, as GitHub answered on 2026-12-10 between
16:56Z and 17:06Z: the commit status ``text-lint`` was ``failure`` (``PR body: it
describes head ... but the head is ...``, set 16:38Z) and the Plan unchecked.
``check-ready`` read PLAN_UNCHECKED -> PLAN_CHECK and ``act`` CHECK_RED -> PUSH,
which runner pressure held. A push cannot fix a body, so a body the lint refused is
BODY_REFUSED, which waits for the lint to run again on the edited body, and both
commands read it. The real PR here is quire#1157 with that status added.
"""

import unittest
import dataclasses
from collections.abc import Sequence

from hamcrest import assert_that, equal_to

from pitboss import machine
from pitboss import facet_types as fc
from pitboss.kinds import Action, Awaited, Tag, Wait

from .readyworld import CHECKED as PLAN_OK
from .readyworld import QUIRE_PULL, Case, read_as, with_statuses

BODY = "PR body: it describes head aaaa but the head is bbbb; rewrite the body"
UNCHECKED = Case(pr=with_statuses(QUIRE_PULL, ("text-lint", "failure", BODY)))
CHECKED = dataclasses.replace(PLAN_OK, pr=UNCHECKED.pr)
ELSEWHERE = Case(pr=with_statuses(QUIRE_PULL, ("text-lint", "failure", "elsewhere")))


def read_by_each(case: Case) -> Sequence[str]:
    """Read a case as ``act`` does, then as ``check-ready`` does.

    Args:
        case: the PR.

    Returns:
        The tag of the state each names.
    """
    return [read_as(case, fc.Sight.WHOLE), read_as(case, fc.Sight.WITHOUT_CI)]


class TestBodyRefused(unittest.TestCase):
    """``act`` and ``check-ready`` read one state for a refused body."""

    def test_one_state_for_both_commands(self) -> None:
        """An unchecked Plan and a refused body are one state to both."""
        assert_that(read_by_each(UNCHECKED), equal_to(2 * ["BODY_REFUSED"]))

    def test_it_waits_for_the_lint_not_for_a_push(self) -> None:
        """The rule of the state is a wait on the check run, never PUSH."""
        do = machine.RULES[Tag.BODY_REFUSED].do
        assert_that(isinstance(do, Wait) and do.on is Awaited.CHECK_RUN, equal_to(True))
        assert_that(do == Action.PUSH, equal_to(False))

    def test_a_plan_checked_pr_waits_too(self) -> None:
        """A checked Plan does not make a push of a refused body."""
        assert_that(read_by_each(CHECKED)[0], equal_to("BODY_REFUSED"))

    def test_another_red_status_is_a_failure_as_before(self) -> None:
        """A red ``text-lint`` that does not name the body is a check red, pushed."""
        found = read_by_each(ELSEWHERE)
        assert_that(found, equal_to(["CHECK_RED", "PLAN_UNCHECKED"]))
