"""Shared shapes of the parser's tests: build, read and say what came out."""

import base64
import dataclasses
import functools
import json
import unittest
from collections.abc import Mapping, Sequence
from typing import TypedDict, Unpack

from hamcrest import assert_that, equal_to
from hamcrest.core.helpers.wrap_matcher import wrap_matcher

from pitboss import parse, pull_numbers, tickets
from pitboss import states as s
from pitboss import handles
from pitboss import kinds
from pitboss.kinds import Tag
from pitboss.pulls import Base
from pitboss.trust import Commented

from . import world

Fields = Mapping[str, str | None]

PULL = kinds.Source.PULL
CHECKS = kinds.Source.CHECKS
FILES = kinds.Source.FILES
COMMENTS = kinds.Source.COMMENTS
ISSUE = kinds.Source.ISSUE


class Answers(TypedDict, total=False):
    """The answers of one PR that a test replaces.

    Attributes:
        pull: the PR.
        comments: its comments.
        checks: the check runs of its head.
        files: the files it changes.
        statuses: the commit statuses of its head.
        rules: the rules of its base branch.
        tickets: the text of each ticket its body fixes.
    """

    pull: str
    comments: str
    checks: str
    files: str
    statuses: str
    rules: str
    tickets: Sequence[tuple[handles.Ref, str]]


# A merge queue rule of the base branch.
QUEUE_RULES = json.dumps([[{"type": "merge_queue", "ruleset_id": 1}]])
# A PR's merge queue branch, as GitHub answers it while the queue has the PR.
ENTRY = json.dumps([[{"ref": "refs/heads/gh-readonly-queue/main/pr-3-" + "c" * 40}]])

BLANK = parse.Texts(
    pull=world.pull(), commented=Commented(comments="[]"), checks="[]", files="[]"
)


def parse_texts(texts: parse.Texts) -> s.PullState | kinds.Unparseable:
    """Parse the texts of PR 3 of ``o/r``.

    Args:
        texts: what was read of it.

    Returns:
        The state.
    """
    return parse.pull(texts, "o/r", 3)


def read(**over: Unpack[Answers]) -> s.PullState | kinds.Unparseable:
    """Parse a PR whose texts are empty lists unless said.

    Args:
        **over: texts of ``parse.Texts`` to replace; ``pull`` is a good PR.

    Returns:
        The state.
    """
    texts = dataclasses.replace(
        BLANK,
        pull=over.get("pull", BLANK.pull),
        commented=Commented(comments=over.get("comments", "[]")),
        checks=over.get("checks", BLANK.checks),
        files=over.get("files", BLANK.files),
        statuses=over.get("statuses", BLANK.statuses),
        base=Base(rules=over.get("rules", BLANK.base.rules)),
        tickets=over.get("tickets", BLANK.tickets),
    )
    return parse_texts(texts)


def built(**kw: object) -> s.PullState | kinds.Unparseable:
    """Parse a PR made by the world builder.

    Args:
        **kw: what ``world.pull_texts`` takes.

    Returns:
        The state.
    """
    return parse_texts(world.pull_texts(**kw))


def read_green(
    comments: str, tickets: Sequence[tuple[handles.Ref, str]] = ()
) -> s.PullState | kinds.Unparseable:
    """Parse a PR with green checks, no changed files and some comments.

    Args:
        comments: the text of the comments.
        tickets: the text of each ticket its body fixes.

    Returns:
        The state.
    """
    checks = world.checks(*world.GREEN)
    return read(comments=comments, checks=checks, files=world.files(), tickets=tickets)


def refused(found: object, source: kinds.Source, field: str) -> None:
    """Check that a result is an Unparseable that names a source and a field.

    Args:
        found: the result.
        source: where it came from.
        field: the field it names.
    """
    assert_that(world.why(found), equal_to((source, field)))


def checked_tag(found: object, tag: Tag) -> object:
    """Check the tag of a result.

    Args:
        found: the result.
        tag: the tag it must carry.

    Returns:
        The result.
    """
    assert_that(getattr(found, "tag", None), equal_to(tag))
    return found


def stated(tag: Tag, **kw: object) -> object:
    """Parse a world PR and check its tag.

    Args:
        tag: the tag the state must carry.
        **kw: what ``built`` takes.

    Returns:
        The state.
    """
    return checked_tag(pull_of(kw), tag)


def sweep_state(
    case: unittest.TestCase,
    rows: Sequence[tuple[kinds.Source, str, Mapping[str, object]]],
) -> None:
    """Check that each world PR is an Unparseable that names a source and a field.

    Args:
        case: the test case that reports each row.
        rows: for each, the source, the field and what ``built`` takes.
    """
    for source, field, kw in rows:
        with case.subTest(source=source, field=field):
            refused(built(**kw), source, field)


def comment_of(comment: str | Fields) -> str:
    """Make a comment from its text or from what ``world.review`` takes.

    Args:
        comment: the text, or the fields of a review.

    Returns:
        The comment.
    """
    if isinstance(comment, str):
        return comment
    return world.review(
        plan=comment.get("plan", "approved"),
        execution=comment.get("execution", "approved"),
        head=comment.get("head") or world.HEAD,
        digest=comment.get("digest") or world.PLAN,
    )


def sweep_thread(
    case: unittest.TestCase,
    rows: Sequence[tuple[str, Sequence[str | Fields]]],
) -> None:
    """Check that each thread has a comment the parser refuses.

    Args:
        case: the test case that reports each row.
        rows: for each, the field it names and its comments.
    """
    for field, thread in rows:
        with case.subTest(field=field):
            found = built(thread=[comment_of(each) for each in thread])
            refused(found, kinds.Source.COMMENTS, field)


def sweep_texts(
    case: unittest.TestCase,
    rows: Sequence[tuple[kinds.Source, str, Answers]],
) -> None:
    """Check that each text the parser reads is refused.

    Args:
        case: the test case that reports each row.
        rows: for each, the source, the field and the texts to replace.
    """
    for source, field, over in rows:
        with case.subTest(source=source, field=field):
            refused(read(**over), source, field)


def sweep_numbers(case: unittest.TestCase, rows: Sequence[tuple[str, str]]) -> None:
    """Check that each list of open numbers is refused.

    Args:
        case: the test case that reports each row.
        rows: for each, the field it names and the text.
    """
    for field, text in rows:
        with case.subTest(field=field):
            refused(pull_numbers.pull_numbers(text, "o/r"), kinds.Source.LIST, field)


def sweep_tickets(
    case: unittest.TestCase,
    rows: Sequence[tuple[kinds.Source, str, str, Sequence[Mapping[str, object]]]],
) -> None:
    """Check that each text of tickets is refused as its first ticket.

    Args:
        case: the test case that reports each row.
        rows: for each, the source, the field, the text and the PRs it is read
            beside (what ``built`` takes for each).
    """
    for source, field, text, pulls in rows:
        with case.subTest(source=source, field=field):
            states = [built(**each) for each in pulls]
            refused(tickets.ticket_states(text, "o/r", states)[0], source, field)


def pull_of(over: Mapping[str, object]) -> s.PullState | kinds.Unparseable:
    """Parse a world PR, with its gates and its thread said as data.

    Args:
        over: what ``world.pull_texts`` takes; ``gates`` are the fields of
            ``parse.Gates`` and each comment of ``thread`` is its text or the
            fields of a review.

    Returns:
        The state.
    """
    fields = dict(over)
    held = fields.pop("gates", {})
    gates = parse.Gates(**held) if isinstance(held, Mapping) else parse.Gates()
    thread = fields.get("thread")
    if isinstance(thread, Sequence):
        fields["thread"] = [
            comment_of(each) for each in thread if isinstance(each, (str, Mapping))
        ]
    return parse.pull(world.pull_texts(**fields), "o/r", 3, gates)


def sweep_kinds(
    case: unittest.TestCase,
    rows: Sequence[tuple[Tag, Mapping[str, object], Mapping[str, object]]],
) -> None:
    """Check the tag of each state, and what it holds.

    Args:
        case: the test case that reports each row.
        rows: for each, the tag, what ``pull_of`` takes, and what the state
            holds: a dotted attribute name for its value or its matcher.
    """
    for tag, over, held in rows:
        with case.subTest(tag=tag.name, over=str(over)):
            found = checked_tag(pull_of(over), tag)
            for name, expected in held.items():
                actual = functools.reduce(getattr, name.split("."), found)
                assert_that(actual, wrap_matcher(expected))


def plan_then(**review: str | None) -> Sequence[str | Fields]:
    """A thread of an approved plan check and then one review.

    Args:
        **review: what ``world.review`` takes.

    Returns:
        The comments, the review as its fields.
    """
    thread: list[str | Fields] = [world.PLAN_OK, review]
    return thread


def tree(*paths: str) -> str:
    """The tree answer of a branch that holds files.

    Args:
        *paths: the files.

    Returns:
        The slurped answer.
    """
    return json.dumps([{"tree": [{"path": p} for p in paths]}])


def answer(text: str) -> str:
    """A contents answer that holds a file.

    Args:
        text: the file.

    Returns:
        The slurped answer.
    """
    return json.dumps([{"content": base64.b64encode(text.encode()).decode()}])
