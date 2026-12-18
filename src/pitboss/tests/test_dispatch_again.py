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

from pitboss import causes, hub, machine, parse
from pitboss import facet_types as fc
from pitboss.kinds import Action
from pitboss.seen import Gates

from .real import DATA

RECORD = DATA / "bats-lang" / "quire" / "1492" / "answers.json.gz"
ANSWERS: Mapping[str, str] = json.loads(gzip.decompress(RECORD.read_bytes()))
HEAD = "caa076c4f698a9ce113fe021beb3122446176b57"
ROOT = "repos/bats-lang/quire/"
DISPATCHED = f"{ROOT}actions/runs?head_sha={HEAD}&event=workflow_dispatch&per_page=100"
PULL = f"{ROOT}pulls/1492"
RUN = json.loads(ANSWERS[DISPATCHED])[0]["workflow_runs"][0]
# The same run dispatched again at the head and failed again.
TWICE = json.dumps([{"workflow_runs": [RUN, {**RUN, "id": RUN["id"] + 1}]}])
READY = json.dumps([{**json.loads(ANSWERS[PULL])[0], "draft": False}])


def action_of(sight: fc.Sight, changed: Mapping[str, str]) -> object:
    """Name the action the machine gives quire#1492, read with one sight.

    Args:
        sight: ``WHOLE`` as ``act`` reads, ``WITHOUT_CI`` as ``check-ready`` does.
        changed: answers that replace the recorded ones, by path.

    Returns:
        The action.
    """
    answers = {**ANSWERS, **changed}

    def recorded(args: Sequence[str]) -> str:
        """Answer a call of ``gh`` as GitHub answered it.

        Args:
            args: the arguments of ``gh``; the last is the path.

        Returns:
            The recorded answer of the path.
        """
        return answers[args[-1]]

    texts = hub.fetch(recorded, "bats-lang/quire", 1492)
    state = parse.pull(texts, "bats-lang/quire", 1492, Gates(sight=sight))
    return machine.next_rule(state).do


class TestDispatchAgain(unittest.TestCase):
    """The draft's one dispatched run failed: it is dispatched again."""

    def test_act_and_check_ready_name_the_same_action(self) -> None:
        """Both read DRAFT_NEEDS_E2E and name DISPATCH."""
        assert_that(
            [action_of(sight, {}) for sight in fc.Sight],
            equal_to([Action.DISPATCH, Action.DISPATCH]),
        )

    def test_a_failure_that_is_not_the_one_dispatched_run_is_pushed(self) -> None:
        """A second dispatched run that failed, none, or a PR that is ready: PUSH."""
        for changed in ({DISPATCHED: TWICE}, {DISPATCHED: "[[]]"}, {PULL: READY}):
            with self.subTest(list(changed)):
                assert_that(action_of(fc.Sight.WHOLE, changed), equal_to(Action.PUSH))


class TestRunOf(unittest.TestCase):
    """A check run that is not a job of Actions is of no dispatched run."""

    def test_a_check_with_no_job_is_not_dispatched_again(self) -> None:
        """Its run is 0, so it is a failure as before."""
        other = {"name": "other", "details_url": "https://example.com/check"}
        assert_that(causes.again([other], ANSWERS[DISPATCHED]), equal_to([]))
