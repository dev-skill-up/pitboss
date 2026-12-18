"""A draft whose one dispatched run failed is dispatched again, by ``act`` too (#728).

bats-lang/quire#1492, a draft approved for its e2e run, as GitHub answered every call
``hub.fetch`` makes on 2026-12-18T20:35Z (``data/bats-lang/quire/1492/answers.json.gz``,
each path's answer, compressed: the tree of the head alone is a megabyte). Its one
``workflow_dispatch`` run, 50374940275, failed when its runners could not reach
github.com, before any test ran. ``check-ready`` read it as ``DRAFT_NEEDS_E2E`` and
printed ``DISPATCH``; ``act`` read the same answers as ``CHECK_RED`` and pushed.
"""

import gzip
import json
import unittest
from collections.abc import Mapping, Sequence

from hamcrest import assert_that, equal_to

from pitboss import hub, machine, parse
from pitboss import facet_types as fc
from pitboss.kinds import Action
from pitboss.seen import Gates

from .real import DATA

RECORD = DATA / "bats-lang" / "quire" / "1492" / "answers.json.gz"
ANSWERS: Mapping[str, str] = json.loads(gzip.decompress(RECORD.read_bytes()))


def recorded(args: Sequence[str]) -> str:
    """Answer a call of ``gh`` as GitHub answered it.

    Args:
        args: the arguments of ``gh``; the last is the path.

    Returns:
        The recorded answer of the path.
    """
    return ANSWERS[args[-1]]


def action_of(sight: fc.Sight) -> object:
    """Name the action the machine gives quire#1492, read with one sight.

    Args:
        sight: ``WHOLE`` as ``act`` reads, ``WITHOUT_CI`` as ``check-ready`` does.

    Returns:
        The action.
    """
    texts = hub.fetch(recorded, "bats-lang/quire", 1492)
    state = parse.pull(texts, "bats-lang/quire", 1492, Gates(sight=sight))
    return machine.next_rule(state).do


class TestDispatchAgain(unittest.TestCase):
    """The draft's one dispatched run failed: it is dispatched again."""

    def test_act_and_check_ready_name_the_same_action(self) -> None:
        """Both read DRAFT_NEEDS_E2E and name DISPATCH."""
        assert_that(
            [action_of(sight) for sight in fc.Sight],
            equal_to([Action.DISPATCH, Action.DISPATCH]),
        )
