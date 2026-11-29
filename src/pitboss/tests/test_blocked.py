"""Stated dependencies and drafts: a PR that waits is Blocked; a draft is reviewed."""

import dataclasses
import json
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, contains_string, equal_to, instance_of

from pitboss import actions, blocking, briefs, machine, parse, waiting
from pitboss import states as s
from pitboss.states import Action as Verb

from . import world
from .doubles import checked, ran

WAIT = world.comments(
    "Opus note\n\nThis cannot be worked on until bats-lang/pwa#329 and #12."
)
PWA = s.Ref(repo="bats-lang/pwa", number=329)
HERE = s.Ref(repo="o/r", number=12)


def issue(state: str) -> str:
    """Make the slurped answer for an issue.

    Args:
        state: ``open`` or ``closed``.

    Returns:
        The text.
    """
    return json.dumps([{"number": 1, "state": state, "body": "x"}])


def read_with(
    items: Sequence[tuple[s.Ref, str]], **kw: object
) -> s.PullState | s.Unparseable:
    """Parse the PR with the items it waits for.

    Args:
        items: each item and its answer.
        **kw: what ``world.texts`` takes.

    Returns:
        The state.
    """
    base = world.texts(**kw)  # type: ignore[arg-type]
    texts = dataclasses.replace(base, blockers=items)
    return parse.pull(texts, "o/r", 3)


class TestBlocked(unittest.TestCase):
    """Blocked."""

    def test_open_item_blocks(self) -> None:
        """A PR that waits for an open item is blocked on it."""
        found = read_with([(PWA, issue("open")), (HERE, issue("closed"))])
        assert_that(found, instance_of(s.Blocked))
        assert_that(getattr(found, "on"), equal_to([PWA]))

    def test_closed_items_do_not_block(self) -> None:
        """A PR whose items are all closed is not blocked."""
        found = read_with([(PWA, issue("closed"))])
        assert_that(found, instance_of(s.Mergeable))  # noqa: SLD801

    def test_unknown_state_is_unparseable(self) -> None:
        """An item with a state of no known kind is unparseable."""
        found = read_with([(PWA, issue("odd"))])
        assert_that(
            world.why(found), equal_to((s.Source.ISSUE, "state"))  # noqa: SLD801
        )  # noqa: SLD801


class TestStated(unittest.TestCase):
    """Stated."""

    def test_forms_of_the_rule(self) -> None:
        """Each way of writing the rule names its items."""
        text = "It can't be worked on until pwa/x#1, #2.\nNothing else #9"
        assert_that(
            blocking.stated(text, "o/r"),
            equal_to([s.Ref(repo="o/r", number=2), s.Ref(repo="pwa/x", number=1)]),
        )

    def test_wanted_reads_body_comments_and_tickets(self) -> None:
        """The PR body, its trusted comments and its tickets all count."""
        pull = world.pull(body="Cannot be worked on until #1")
        tickets = [
            (
                s.Ref(repo="t/t", number=7),
                json.dumps([{"body": "cannot be worked on until #3"}]),
            )
        ]
        found = waiting.wanted(pull, WAIT, tickets, "o/r")
        assert_that(
            found,
            equal_to(
                [
                    s.Ref(repo="bats-lang/pwa", number=329),
                    s.Ref(repo="o/r", number=1),
                    s.Ref(repo="o/r", number=12),
                    s.Ref(repo="t/t", number=3),
                ]
            ),
        )

    def test_wanted_of_unreadable_pull_is_none(self) -> None:
        """An unreadable answer names no items."""
        assert_that(waiting.wanted("x", "[]", [], "o/r"), equal_to([]))

    def test_untrusted_comment_does_not_block(self) -> None:
        """Only trusted comments state a dependency."""
        text = world.comments("cannot be worked on until #5", who="CONTRIBUTOR")
        assert_that(waiting.wanted(world.pull(), text, [], "o/r"), equal_to([]))


class TestDraft(unittest.TestCase):
    """Draft."""

    def test_draft_gets_a_plan_review(self) -> None:
        """A draft nobody reviewed gets a review of the Plan only."""
        found = world.state(draft=True, thread=[world.PLAN_OK])  # noqa: SLD801
        assert_that(found, instance_of(s.DraftUnreviewed))

    def test_draft_review_is_written(self) -> None:
        """The review of a draft is written like any other."""
        found = world.state(draft=True, thread=[world.PLAN_OK])  # noqa: SLD801
        out, wrote = ran(
            Verb.REVIEW_PLAN, found, checked(actions.Ask(text="plan fine"))
        )
        assert_that(wrote[0].text.startswith("Independent review"), equal_to(True))
        assert_that(out.do, equal_to(Verb.REVIEW_PLAN))  # type: ignore[union-attr]


class TestBriefs(unittest.TestCase):
    """Briefs and rules."""

    def test_blocked_names_what_it_waits_for(self) -> None:
        """The brief names each item."""
        pr = world.state(draft=True, thread=[WAIT]).pr  # type: ignore[union-attr]
        state = s.Blocked(pr=pr, on=[PWA, HERE])
        assert_that(
            briefs.brief(state),
            equal_to("PR #3: cannot be worked on until bats-lang/pwa#329, o/r#12"),
        )
        assert_that(machine.next_rule(state).do, equal_to(Verb.REPORT))

    def test_draft_brief_says_plan_only(self) -> None:
        """The brief of a draft review says the Execution waits."""
        found = world.state(draft=True, thread=[world.PLAN_OK])  # noqa: SLD801
        assert_that(  # noqa: SLD801
            briefs.brief(found), contains_string("the Execution waits")
        )  # noqa: SLD801
        assert_that(  # noqa: SLD801
            machine.next_rule(found).do, equal_to(Verb.REVIEW_PLAN)
        )  # noqa: SLD801
