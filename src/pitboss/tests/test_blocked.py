"""Stated dependencies and drafts: a PR that waits is Blocked; a draft is reviewed."""

import dataclasses
import json
import unittest
from collections.abc import Sequence


from pitboss.trust import Commented
from pitboss import actions, blocking, briefs, parse, waiting
from pitboss import states as s
import pitboss.handles as handles
import pitboss.kinds as kinds
from pitboss.kinds import Action as Verb, Tag

from . import world
from . import patterns as pat
from . import rulings

WAIT = world.comments(
    "Opus note\n\nThis cannot be worked on until bats-lang/pwa#329 and #12."
)
PWA = handles.Ref(repo="bats-lang/pwa", number=329)
HERE = handles.Ref(repo="bats-lang/pwa", number=12)

# The field of quire#919 as it is written there (pitboss#755): its PR, quire#1411,
# is named only in the notes that explain the two items it waits for.
EXPLAINED = (
    "Depends on (worked after they merge): bats-lang/repository-prototype#1127 "
    "(templates for this change's `check.yml` and `mutation.yml`, which "
    "quire#1411's `canonical-files` check needs), bats-lang/relock-scratch#137 (a "
    "relock-scratch pull request that runs the changed `mutation.yml` job on "
    "`pull_request`, whose job URL quire#1411's body must cite for text-lint's "
    "scratch-run row).\n"
)
WAITED_FOR = [
    handles.ticket_ref(f"bats-lang/{name}", number)
    for name, number in (("relock-scratch", 137), ("repository-prototype", 1127))
]


def issue(state: str) -> str:
    """Make the slurped answer for an issue.

    Args:
        state: ``open`` or ``closed``.

    Returns:
        The text.
    """
    return json.dumps([{"number": 1, "state": state, "body": "x"}])


def read_with(
    items: Sequence[tuple[handles.Ref, str]],
) -> s.PullState | kinds.Unparseable:
    """Parse the PR with the items it waits for.

    Args:
        items: each item and its answer.

    Returns:
        The state.
    """
    texts = dataclasses.replace(world.pull_texts(), blockers=items)
    return parse.pull(texts, "o/r", 3)


class TestBlocked(unittest.TestCase):
    """Blocked."""

    def test_open_item_blocks(self) -> None:
        """A PR that waits for an open item is blocked on it."""
        found = read_with([(PWA, issue("open")), (HERE, issue("closed"))])
        pat.typed(found, Tag.BLOCKED)
        pat.same(getattr(found, "on"), [PWA])

    def test_closed_items_do_not_block(self) -> None:
        """A PR whose items are all closed is not blocked."""
        pat.typed(read_with([(PWA, issue("closed"))]), Tag.MERGEABLE)

    def test_unknown_state_is_unparseable(self) -> None:
        """An item with a state of no known kind is unparseable."""
        pat.why_is(read_with([(PWA, issue("odd"))]), kinds.Source.ISSUE, "state")


class TestStated(unittest.TestCase):
    """Stated."""

    def test_forms_of_the_rule(self) -> None:
        """Each way of writing the rule names its items."""
        text = "It can't be worked on until pwa/x#1, #2.\nNothing else #9"
        pat.same(
            blocking.stated(text, "o/r"),
            [handles.Ref(repo="pwa/x", number=1), handles.Ref(repo="pwa/x", number=2)],
        )

    def test_wanted_reads_body_comments_and_tickets(self) -> None:
        """The PR body, its trusted comments and its tickets all count."""
        pull = world.pull(body="Cannot be worked on until #1")
        tickets = [
            (
                handles.Ref(repo="t/t", number=7),
                json.dumps([{"body": "cannot be worked on until #3"}]),
            )
        ]
        found = waiting.wanted(pull, Commented(comments=WAIT), tickets, "o/r")
        pat.same(
            found,
            [
                handles.Ref(repo="bats-lang/pwa", number=12),
                handles.Ref(repo="bats-lang/pwa", number=329),
                handles.Ref(repo="o/r", number=1),
                handles.Ref(repo="t/t", number=3),
            ],
        )

    def test_wanted_never_names_a_ticket_the_pull_fixes(self) -> None:
        """A PR that quotes its ticket's "blocked on this one" does not wait on it."""
        pull = world.pull(
            body='Fixes #599\n\n* Line 3, "... filed with this change as p2 and'
            ' blocked on this one": met.\n"Blocked on this one" is the ticket\'s'
            " relation to #599 on GitHub."
        )
        tickets = [(handles.Ref(repo="o/r", number=599), issue("open"))]
        pat.same(waiting.wanted(pull, Commented(comments="[]"), tickets, "o/r"), [])

    def test_an_item_named_in_an_explanation_is_not_waited_for(self) -> None:
        """A field whose notes name the PR states only its two items."""
        pat.same(blocking.stated(EXPLAINED, "bats-lang/quire"), WAITED_FOR)

    def test_wanted_never_names_the_pull_its_ticket_explains(self) -> None:
        """A PR its ticket's notes name does not wait on itself."""
        repo = "bats-lang/quire"
        ticket = (
            handles.Ref(repo=repo, number=919),
            json.dumps([{"body": EXPLAINED}]),
        )
        found = waiting.wanted(
            world.pull(body="Fixes #919"), Commented(comments="[]"), [ticket], repo
        )
        pat.same(found, WAITED_FOR)

    def test_wanted_of_unreadable_pull_is_none(self) -> None:
        """An unreadable answer names no items."""
        pat.same(waiting.wanted("x", Commented(comments="[]"), [], "o/r"), [])

    def test_untrusted_comment_does_not_block(self) -> None:
        """Only trusted comments state a dependency."""
        text = world.comments("cannot be worked on until #5", who="CONTRIBUTOR")
        pat.same(waiting.wanted(world.pull(), Commented(comments=text), [], "o/r"), [])


class TestDraft(unittest.TestCase):
    """Draft."""

    def test_draft_gets_a_plan_review(self) -> None:
        """A draft nobody reviewed gets a review of the Plan only."""
        pat.typed(pat.planned(draft=True), Tag.DRAFT_UNREVIEWED)

    def test_draft_review_is_written(self) -> None:
        """The review of a draft is written like any other."""
        ask = pat.plan_only("plan fine")
        out, wrote = pat.ran(Verb.REVIEW_PLAN, pat.planned(draft=True), ask)
        pat.same(wrote[0].text.startswith("Independent review"), True)
        assert isinstance(out, actions.Done)
        pat.same(out.do, Verb.REVIEW_PLAN)


class TestBriefs(unittest.TestCase):
    """Briefs and rules."""

    def test_blocked_names_what_it_waits_for(self) -> None:
        """The brief names each item."""
        state = s.Blocked(pr=pat.world_pr(), on=[PWA, HERE])
        pat.same(
            briefs.brief(state),
            "PR #3: cannot be worked on until bats-lang/pwa#329, bats-lang/pwa#12",
        )
        rulings.waits_on(state, kinds.Awaited.ITEMS)

    def test_draft_brief_says_plan_only(self) -> None:
        """The brief of a draft review says the Execution waits."""
        found = pat.planned(draft=True)
        pat.briefed(found, "the Execution waits")
        pat.next_is(found, Verb.REVIEW_PLAN)
