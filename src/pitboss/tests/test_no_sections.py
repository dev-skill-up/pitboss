"""A body that lacks a section waits for its edit, never a push (pitboss#694).

``pitboss next --repo bats-lang/repository-prototype`` on 2026-12-10 said ``PUSH: PR
#1082: add the sections Plan, Execution to the body``. The parse was right (the body
had only ``## Head`` and ``## Evidence``), but the machine answered ``Verb.PUSH`` and
``act`` ran ``git push`` of a checkout whose HEAD was the PR's head, which sends
nothing and cannot add a section; from another cwd it failed ``not a git repository``.
Runner pressure held the push, though a body edit needs no runner. A push cannot fix a
body (pitboss#681 says it of ``BODY_REFUSED``), so the state waits for the agent's body
edit, bounded, and an edit that never comes is read as overdue.
"""

import contextlib
import datetime
import io
import unittest
from collections.abc import Mapping, Sequence

from hamcrest import assert_that, contains_string, equal_to

from pitboss import ambients, cli, dispatch, machine
from pitboss.kinds import Awaited, Tag, Wait

from . import cliworld, world
from .doubles import Program, Writing

BODY = "## Head\n\nHead: abc\n\n## Evidence\n\nnone\n"
NO_SECTIONS = cliworld.answers(world.pull(body=BODY))


def command(argv: Sequence[str], table: Mapping[str, str]) -> tuple[int, str, Writing]:
    """Run a command against a faked repository, at the clock of ``cliworld``.

    Args:
        argv: the command line.
        table: what the repository answers.

    Returns:
        The exit status, what it printed and the ``gh`` it ran.
    """
    gh = cliworld.fake(runs=table)
    ambient = ambients.Ambient(
        shell=lambda line: "", bats=Program(), now=lambda: cliworld.NOW
    )
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(list(argv), gh, Program(), ambient)
    return code, out.getvalue(), gh


SECTIONED = cliworld.queued(world.pull(), 4)
SLOW = cliworld.queued(world.pull(body=BODY), 4)


class TestNoSections(unittest.TestCase):
    """The state that lacks a section is answered by something a body edit ends."""

    def test_the_rule_is_a_bounded_wait_for_the_body_edit(self) -> None:
        """The rule waits on an edit of the body, for a bound; no push is run."""
        wait = Wait(on=Awaited.BODY_EDIT, until=datetime.timedelta(hours=3))
        found = (machine.RULES[Tag.NO_SECTIONS].do, Tag.NO_SECTIONS in dispatch.PUSHING)
        assert_that(found, equal_to((wait, False)))

    def test_act_writes_and_pushes_nothing(self) -> None:
        """``act`` says the PR waits; ``git`` is not run, nothing is written."""
        code, out, gh = command(["act", "o/r", "3"], NO_SECTIONS)
        assert_that((code, gh.written), equal_to((0, [])))
        assert_that(out, contains_string("Waiting(on=<Awaited.BODY_EDIT"))

    def test_next_says_the_wait_with_the_missing_sections(self) -> None:
        """``next`` names the sections to add and does not call it a ``PUSH``."""
        _, out, _ = command(["next", "--repo", "o/r"], NO_SECTIONS)
        assert_that("PUSH:" in out, equal_to(False))
        assert_that(out, contains_string("WAIT: PR #3: add the sections Plan, Exec"))

    def test_the_event_is_the_body_and_the_bound_ends_in_the_stall(self) -> None:
        """A body with its sections is no wait; one still without them, 4 h, stalls."""
        _, said, _ = command(["next", "--repo", "o/r"], SECTIONED)
        assert_that("add the sections" in said, equal_to(False))
        _, late, _ = command(["next", "--repo", "o/r"], SLOW)
        assert_that(late, contains_string("STALLED: PR #3: add the sections Plan"))
        assert_that(late, contains_string("it waited on BODY_EDIT for 4h00m"))

    def test_it_is_not_held_by_runner_pressure(self) -> None:
        """No action of ``PRESSURE_HOLDS`` is its rule, so no pressure holds it."""
        do = machine.RULES[Tag.NO_SECTIONS].do
        assert_that(do in machine.PRESSURE_HOLDS, equal_to(False))
