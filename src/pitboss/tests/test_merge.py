"""Merging: how the base takes a PR is read by the parser; a failed call is a result."""

import dataclasses
import json
import unittest

from hamcrest import assert_that, equal_to, instance_of

from pitboss import actions, hub
from pitboss import states as s
from pitboss.states import Action as Verb

from . import world
from .doubles import PR, Spy, mergeable

QUEUE = json.dumps([[{"type": "deletion"}, {"type": "merge_queue", "ruleset_id": 1}]])
PLAIN = json.dumps([[{"type": "pull_request"}, {"type": "deletion"}]])


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Refusing:
    """An edge whose write fails as a program would."""

    def write(self, w: actions.Write) -> None:  # noqa: SLD303
        """Fail.

        Args:
            w: the write.

        Raises:
            actions.Failure: always.
        """
        raise actions.Failure(status=1, message=f"{w.do.name}: HTTP 405")


class TestMergeHow(unittest.TestCase):
    """The parser says how the base takes the PR."""

    def test_queue_rule(self) -> None:
        """A merge queue rule on the base makes the state a queue merge."""
        found = world.state(rules=QUEUE)
        assert isinstance(found, s.Mergeable)
        assert_that(found.how, equal_to(s.Merge.QUEUE))

    def test_no_queue_rule(self) -> None:
        """Without one, the merge is direct."""
        found = world.state(rules=PLAIN)
        assert isinstance(found, s.Mergeable)
        assert_that(found.how, equal_to(s.Merge.DIRECT))

    def test_unreadable_rules(self) -> None:
        """Rules that are not rules are Unparseable, naming the source."""
        found = world.state(rules="x")
        assert_that(world.why(found)[0], equal_to(s.Source.RULES))


class TestMergeWrite(unittest.TestCase):
    """The action writes the way the state says."""

    def test_action_passes_how(self) -> None:
        """The action hands the state's how to the edge."""
        spy = Spy()
        actions.run(
            Verb.MERGE, s.Mergeable(pr=PR, how=s.Merge.QUEUE), actions.Ask(), spy
        )
        assert_that(spy.recorded[0].how, equal_to(s.Merge.QUEUE))


class TestFailed(unittest.TestCase):
    """A failed call is a result, never a raise."""

    def test_failed_outcome(self) -> None:
        """The outcome carries the status and what the program said."""
        out = actions.run(
            Verb.MERGE,
            mergeable(PR),
            actions.Ask(),
            Refusing(),
        )
        assert_that(
            out,
            equal_to(
                actions.Failed(do=Verb.MERGE, status=1, message="MERGE: HTTP 405")
            ),
        )

    def test_first_failure_stops_comments(self) -> None:
        """Writing several comments stops at the first that fails."""
        out = actions.writes(Refusing(), Verb.REVIEW, 3, ["a", "b"])
        assert_that(out, instance_of(actions.Failed))

    def test_call_program_failure(self) -> None:
        """A program that exits non-zero raises a Failure with its stderr."""
        with self.assertRaises(actions.Failure) as caught:
            hub.call_program("sh", ["-c", "echo said >&2; exit 3"])
        assert_that(
            caught.exception, equal_to(actions.Failure(status=3, message="said"))
        )
