"""An approved, ready PR with no auto-merge is armed by the next parse (pitboss#748).

bats-lang/bats#811 was a draft whose required check was skipped, which GitHub counts
as passed, so the arming right after its ready write was refused: "Pull request is in
clean status". Then its checks ran: ``mergeable_state`` blocked, ``auto_merge`` null,
which was read ``CHECKS_PENDING``, a wait, and nothing armed it. GitHub arms no PR it
could merge now (clean, unstable), so only a blocked one is to be armed.
"""

import dataclasses
import unittest
from collections.abc import Mapping

from hamcrest import assert_that, equal_to

from pitboss import briefs, machine, parse
from pitboss.any_state import State
from pitboss.kinds import Action as Verb, Awaited, Wait
from pitboss.pulls import Base

from . import oneparseworld as opw
from . import patterns as pat
from . import world
from .shapes import ENTRY, QUEUE_RULES

RUNNING: Mapping[str, object] = {"run": opw.RUNNING, "mergeable_state": "blocked"}
ARMED = {"auto_merge": {"merge_method": "merge"}}


def read(
    over: Mapping[str, object],
    gates: parse.Gates = parse.Gates(),
    base: Base = Base(),
) -> State:
    """Read an approved, ready PR whose check runs.

    Args:
        over: fields of the PR to replace.
        gates: holds and pressure.
        base: the rules of its base branch and its merge queue branches.

    Returns:
        Its state.
    """
    texts = dataclasses.replace(world.pull_texts(**{**RUNNING, **over}), base=base)
    return parse.pull(texts, opw.REPO, 3, gates)


def name(state: State) -> str:
    """Say a state's tag.

    Args:
        state: the state.

    Returns:
        The name.
    """
    return state.tag.name


class TestParse(unittest.TestCase):
    """The parser says whether an approved PR whose checks run is to be armed."""

    def test_unarmed(self) -> None:
        """Blocked with ``auto_merge`` null, under a merge queue or none."""
        found = [name(read({})), name(read({}, base=Base(rules=QUEUE_RULES)))]
        assert_that(found, equal_to(["UNARMED"] * 2))

    def test_what_is_not_armed_waits(self) -> None:
        """Armed or queued already, refused by GitHub, held, or not reviewed here."""
        found = {
            "armed": read(ARMED),
            "queued": read({}, base=Base(rules=QUEUE_RULES, queue=ENTRY)),
            "clean": read({"mergeable_state": "clean"}),
            "unstable": read({"mergeable_state": "unstable"}),
            "not computed": read({"mergeable_state": "unknown"}),
            "hold label": read({"labels": [{"name": "hold"}]}),
            "hold": read({}, parse.Gates(hold=True)),
            "pressure": read({}, parse.Gates(pressure=True)),
            "relock": read(opw.RELOCK),
        }
        assert_that(
            {why: name(state) for why, state in found.items()},
            equal_to(dict.fromkeys(found, "CHECKS_PENDING")),
        )


class TestMachine(unittest.TestCase):
    """The next action of the unarmed PR is to arm it; of the armed one, to wait."""

    def test_the_next_action(self) -> None:
        """ENQUEUE once, then the wait for the checks."""
        pat.next_is(read({}), Verb.ENQUEUE)
        rule = machine.next_rule(read(ARMED)).do
        assert isinstance(rule, Wait)
        assert_that(rule.on, equal_to(Awaited.CHECK_RUN))

    def test_check_ready_passes(self) -> None:
        """Its review is what ``check-ready`` reads, not whether it is armed."""
        assert_that(machine.merge_ready(read({})), equal_to(True))


class TestAction(unittest.TestCase):
    """ENQUEUE takes the unarmed PR."""

    def test_the_write(self) -> None:
        """One write, the arming."""
        out, wrote = pat.ran(Verb.ENQUEUE, read({}))
        arming = [(Verb.ENQUEUE, 3)]
        pat.done_with(out, [(w.do, w.number) for w in wrote], arming)

    def test_the_brief(self) -> None:
        """It says to enable auto-merge, and names the check that runs."""
        said = "PR #3: enable auto-merge, it merges once these pass: ci"
        assert_that(briefs.brief(read({})), equal_to(said))
