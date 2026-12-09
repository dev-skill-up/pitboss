"""Merging: how the base takes a PR is read by the parser; a failed call is a result."""

import dataclasses
import json
import unittest
from typing import NoReturn

from pitboss import actions, dispatch, hub, outcomes
from pitboss import states as s
from pitboss import kinds
from pitboss.kinds import Action as Verb, Tag

from . import world
from .doubles import PR, mergeable
from . import patterns as pat
from .patterns import briefed, typed, next_is, same, narrowed
from .rulings import waits_on

QUEUE = json.dumps([[{"type": "deletion"}, {"type": "merge_queue", "ruleset_id": 1}]])
PLAIN = json.dumps([[{"type": "pull_request"}, {"type": "deletion"}]])


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Refusing:
    """An edge whose write fails as a program would."""

    _status: int = 1

    def write(self, w: actions.Write) -> NoReturn:
        """Fail, and so return nothing.

        Args:
            w: the write.

        Raises:
            outcomes.Failure: always.
        """
        raise outcomes.Failure.of(status=self._status, message=f"{w.do.name}: HTTP 405")


class TestMergeHow(unittest.TestCase):
    """The parser says how the base takes the PR."""

    def test_queue_rule(self) -> None:
        """A merge queue rule on the base makes the state a queue merge."""
        found = pat.state(rules=QUEUE)
        typed(found, Tag.QUEUEABLE)

    def test_auto_merge_enabled_is_queued(self) -> None:
        """Auto-merge on the PR means the queue has it: wait."""
        found = pat.state(rules=QUEUE, auto_merge={"merge_method": "MERGE"})
        found = narrowed(found, s.Plain, Tag.QUEUED)
        waits_on(found, kinds.Awaited.MERGE_QUEUE)
        briefed(found, "wait for the queue")

    def test_no_queue_rule(self) -> None:
        """Without one, the merge is direct."""
        found = pat.state(rules=PLAIN)
        typed(found, Tag.MERGEABLE)

    def test_unreadable_rules(self) -> None:
        """Rules that are not rules are Unparseable, naming the source."""
        found = pat.state(rules="x")
        same(world.why(found)[0], kinds.Source.RULES)


class TestEnqueue(unittest.TestCase):
    """A queue branch enables auto-merge."""

    def test_enqueue_enables_auto_merge(self) -> None:
        """The action writes the one enqueue, and is done."""
        found = pat.state(rules=QUEUE)
        assert isinstance(found, s.Queueable)
        out, wrote = pat.ran(Verb.ENQUEUE, found)
        same(out, outcomes.Done(do=Verb.ENQUEUE))
        same([(w.do, w.number) for w in wrote], [(Verb.ENQUEUE, 3)])

    def test_the_brief_says_what_it_enables(self) -> None:
        """The line names the PR, the repository and the head."""
        found = pat.state(rules=QUEUE)
        pat.briefed(
            found,
            f"PR #3: enable auto-merge (merge queue) for o/r#3 at head {world.HEAD}",
        )

    def test_the_machine_enqueues_it(self) -> None:
        """The state's one action is ENQUEUE."""
        found = pat.state(rules=QUEUE)
        assert isinstance(found, s.Queueable)
        next_is(found, Verb.ENQUEUE)


class TestFailed(unittest.TestCase):
    """A failed call is a result, never a raise."""

    def test_failed_outcome(self) -> None:
        """The outcome carries the status and what the program said."""
        out = dispatch.run(
            Verb.MERGE,
            mergeable(PR),
            actions.Ask(),
            Refusing(),
        )
        same(out, outcomes.Failed(do=Verb.MERGE, status=1, message="MERGE: HTTP 405"))

    def test_first_failure_stops_comments(self) -> None:
        """Writing several comments stops at the first that fails."""
        out = outcomes.settled(
            Verb.REVIEW, lambda: actions.writes(Refusing(), Verb.REVIEW, 3, ["a", "b"])
        )
        typed(out, outcomes.Failed)

    def test_a_refusal_of_the_edge_is_refused(self) -> None:
        """A refusal raised by the edge is the outcome ``Refused``."""

        def refuse() -> outcomes.Outcome:
            raise outcomes.Refusal("no")

        same(
            outcomes.settled(Verb.PUSH, refuse),
            outcomes.Refused(do=Verb.PUSH, why="no"),
        )

    def test_call_program_failure(self) -> None:
        """A program that exits non-zero raises a Failure with its stderr."""
        with self.assertRaises(outcomes.Failure) as caught:
            hub.call_program("sh", ["-c", "echo said >&2; exit 3"])
        same((caught.exception.status, caught.exception.message), (3, "said"))
