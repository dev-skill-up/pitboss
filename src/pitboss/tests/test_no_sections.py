"""A PR whose body lacks a section waits for the body's edit, never a push (pitboss#694).

``pitboss next --repo bats-lang/repository-prototype`` on 2026-12-10 said ``PUSH: PR
#1082: add the sections Plan, Execution to the body``. The parse was right (the body
had only ``## Head`` and ``## Evidence``), but the machine answered ``Verb.PUSH`` and
``act`` ran ``git push`` of a checkout whose HEAD was the PR's head, which sends
nothing and cannot add a section; from another cwd it failed ``not a git repository``.
Runner pressure held the push, though a body edit needs no runner. A push cannot fix a
body (pitboss#681 says it of ``BODY_REFUSED``), so the state waits for the agent's body
edit, bounded, and an edit that never comes is read as overdue.
"""

import datetime
import unittest

from hamcrest import assert_that, equal_to, is_, not_

from pitboss import dispatch, machine
from pitboss.kinds import Action as Verb, Tag, Wait

from . import cliworld, world
from .test_waits import command

BODY = "## Head\n\nHead: abc\n\n## Evidence\n\nnone\n"
NO_SECTIONS = cliworld.answers(world.pull(body=BODY))


class TestNoSections(unittest.TestCase):
    """The state that lacks a section is answered by something a body edit ends."""

    def test_the_rule_is_not_a_push(self) -> None:
        """The machine does not answer ``PUSH`` for a body without its sections."""
        assert_that(machine.RULES[Tag.NO_SECTIONS].do, not_(equal_to(Verb.PUSH)))

    def test_the_rule_is_a_bounded_wait_for_the_body_edit(self) -> None:
        """The rule waits on an edit of the body, for a bound."""
        do = machine.RULES[Tag.NO_SECTIONS].do
        assert_that(isinstance(do, Wait), is_(True))
        assert isinstance(do, Wait)
        assert_that(do.on.name, equal_to("BODY_EDIT"))
        assert_that(do.until, equal_to(datetime.timedelta(hours=3)))

    def test_the_push_is_not_run_for_it(self) -> None:
        """``dispatch`` has no push for the tag, so no checkout's HEAD is read."""
        assert_that(Tag.NO_SECTIONS in dispatch.PUSHING, is_(False))

    def test_act_writes_and_pushes_nothing(self) -> None:
        """``act`` on the PR says it waits; ``git`` is not run and nothing is written."""
        code, out, gh = command(["act", "o/r", "3"], NO_SECTIONS)
        assert_that((code, gh.written), equal_to((0, [])))
        assert_that("Waiting(on=<Awaited.BODY_EDIT" in out, is_(True), out)

    def test_next_says_the_wait_with_the_missing_sections(self) -> None:
        """``next`` names the sections to add and does not call it a ``PUSH``."""
        _, out, _ = command(["next", "--repo", "o/r"], NO_SECTIONS)
        assert_that("PUSH:" in out, is_(False), out)
        assert_that("WAIT: PR #3: add the sections Plan, Execution" in out, is_(True), out)
