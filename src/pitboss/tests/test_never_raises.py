"""Whatever GitHub answers, the parser gives a state; it never raises."""

import dataclasses
import json
import unittest
from collections.abc import Iterator, Mapping, Sequence

from hamcrest import assert_that, empty

from pitboss import cli, hub, parse
from pitboss.pulls import Base as OnBase
from pitboss import states as s
from pitboss import handles
from pitboss import kinds
from pitboss.handles import Input
from pitboss.trust import Commented

from .doubles import fail
from .shapes import ENTRY, QUEUE_RULES as RULES
from . import world

JUNK: Sequence[object] = (
    None,
    1,
    -1,
    1.5,
    True,
    "x",
    "",
    [],
    {},
    [None],
    [[]],
    {"a": 1},
    10**30,
)
RAW = ("", "x", "null", "[]", "{}", "[1]", '"x"', "[null]", "[[1]]", '[{"a":1}]')
URL = "https://github.com/o/r/actions/runs/77/job/88"
WHEN = "2026-11-29T20:10:00Z"
RED = {"id": 1, "name": "cf", "status": "completed", "conclusion": "failure"}
RED |= {"started_at": WHEN, "completed_at": WHEN, "details_url": URL}
CHECKS = json.dumps([{"check_runs": [RED]}])
GATE = {"id": 1, "context": "adversarial-review", "state": "pending"}
GATE |= {"description": "d", "updated_at": WHEN}
STATUSES = json.dumps([{"statuses": [GATE]}])
TREE = json.dumps([{"tree": [{"path": "a/b.txt"}]}])
NOTES = json.dumps([[{"message": "a/b.txt is wrong"}]])
COMMITS = json.dumps([{"commit": {"committer": {"date": WHEN}}}])
TICKET = '[{"body": "t", "state": "open"}]'
LEARNED = Input(
    check="cf", repo="o/x", commits=COMMITS, tree=TREE, own="[]", notes=NOTES
)


def places(value: object, path: Sequence[object] = ()) -> Iterator[Sequence[object]]:
    """Walk every place of a decoded answer.

    Args:
        value: the answer.
        path: where ``value`` is.

    Yields:
        The path of each place.
    """
    yield path
    children = (
        value.items()
        if isinstance(value, dict)
        else enumerate(value) if isinstance(value, list) else ()
    )
    for key, child in children:
        yield from places(child, (*path, key))


def put(value: object, path: Sequence[object], junk: object) -> object:
    """Replace one place of a decoded answer.

    Args:
        value: the answer.
        path: the place.
        junk: what to put there.

    Returns:
        A copy with the place replaced.
    """
    if not path:
        return junk
    key, rest = path[0], path[1:]
    if isinstance(value, dict):
        return {**value, key: put(value[key], rest, junk)}
    assert isinstance(value, list) and isinstance(key, int)
    return [*value[:key], put(value[key], rest, junk), *value[slice(key + 1, None)]]


def known(found: object) -> bool:
    """Say whether a value is a state.

    Args:
        found: what the parser gave.

    Returns:
        Whether it is.
    """
    return isinstance(found, (*s.PullState.__args__, kinds.Unparseable))


def item(number: int) -> handles.Ref:
    """An item of the PR's repository.

    Args:
        number: its number.

    Returns:
        The reference.
    """
    return handles.Ref(repo="o/r", number=number)


def base() -> parse.Texts:
    """Texts that read as a failed check with a branch of another repository.

    Returns:
        The texts.
    """
    texts = world.pull_texts(checks=CHECKS, statuses=STATUSES, auto_merge={"x": 1})
    return dataclasses.replace(
        texts,
        base=OnBase(rules=RULES, queue=ENTRY),
        failed=dataclasses.replace(texts.failed, learned=[LEARNED]),
        tickets=[(item(7), TICKET)],
        blockers=[(item(9), TICKET)],
    )


def answers(texts: parse.Texts) -> Mapping[str, str]:
    """The answers of the texts that are text, by name.

    Args:
        texts: what was read.

    Returns:
        Each answer.
    """
    return {
        "pull": texts.pull,
        "comments": texts.commented.comments,
        "checks": texts.checks,
        "files": texts.files,
        "statuses": texts.statuses,
        "rules": texts.base.rules,
        "queue": texts.base.queue,
    }


def swapped(texts: parse.Texts, name: str, value: str) -> parse.Texts:
    """Replace one answer of the texts.

    Args:
        texts: what was read.
        name: the answer.
        value: what it says instead.

    Returns:
        The texts.
    """
    now = {**answers(texts), name: value}
    return dataclasses.replace(
        texts,
        pull=now["pull"],
        commented=dataclasses.replace(texts.commented, comments=now["comments"]),
        checks=now["checks"],
        files=now["files"],
        statuses=now["statuses"],
        base=OnBase(rules=now["rules"], queue=now["queue"]),
    )


def misread(cases: Iterator[tuple[str, parse.Texts]]) -> Sequence[str]:
    """Run the parser over texts and name each that raised or gave no state.

    Args:
        cases: a label and the texts.

    Returns:
        The labels that failed.
    """
    return [label for label, texts in cases if not known(parse.pull(texts, "o/r", 3))]


def damaged() -> Iterator[tuple[str, parse.Texts]]:
    """Make texts with one answer replaced by junk, at every place of every answer.

    Yields:
        A label and the texts.
    """
    start = base()
    for name in ("pull", "comments", "checks", "files", "statuses", "rules", "queue"):
        for raw in RAW:
            yield f"{name} {raw!r}", swapped(start, name, raw)
        value = json.loads(answers(start)[name])
        for path in places(value):
            for junk in JUNK:
                text = json.dumps(put(value, path, junk))
                yield f"{name} {path} {junk!r}", swapped(start, name, text)


def damaged_inputs() -> Iterator[tuple[str, parse.Texts]]:
    """Make texts with the edge's other answers replaced by junk.

    Yields:
        A label and the texts.
    """
    start = base()
    for raw in (*RAW, '[{"commit": 1}]', '[{"commit": {"committer": 1}}]'):
        for field in ("commits", "tree", "own", "notes"):
            learned = dataclasses.replace(LEARNED, **{field: raw})
            yield f"learned {field} {raw!r}", dataclasses.replace(
                start, failed=dataclasses.replace(start.failed, learned=[learned])
            )
        held = [(item(7), raw)]
        both = {
            "tickets": dataclasses.replace(start, tickets=held),
            "blockers": dataclasses.replace(start, blockers=held),
        }
        for name, texts in both.items():
            yield f"{name} {raw!r}", texts
        asked = Commented(comments=start.commented.comments, permissions=[("x", raw)])
        yield f"permissions {raw!r}", dataclasses.replace(start, commented=asked)


class TestParserNeverRaises(unittest.TestCase):
    """Every reader."""

    def test_every_place_of_every_answer(self) -> None:
        """Junk at any place of an answer is a state."""
        assert_that(misread(damaged()), empty())

    def test_every_answer_the_edge_adds(self) -> None:
        """Junk in what the edge read of other repositories is a state."""
        assert_that(misread(damaged_inputs()), empty())


GOOD = {
    "pulls/3": world.pull(),
    "issues/3/comments": world.comments("x"),
    "check-runs": CHECKS,
    "pulls/3/files": world.files("a"),
    "actions/runs/77": json.dumps(
        [{"path": ".github/workflows/cf.yml", "head_sha": "s"}]
    ),
}


def good(path: str) -> str:
    """Answer one read well.

    Args:
        path: the REST path.

    Returns:
        Its answer.
    """
    return next((v for k, v in GOOD.items() if k in path), "[]")


def answering(key: str, mode: str) -> hub.Runner:
    """A ``gh`` that answers well, except one read, which fails or answers junk.

    Args:
        key: the part of the path whose answer is replaced.
        mode: ``fail`` to exit non-zero, else the text to answer.

    Returns:
        The runner.
    """

    def run(args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of ``gh``.

        Returns:
            The answer.
        """
        path = args[-1]
        if key in path and mode == "fail":
            fail(1, "gh: Not Found (HTTP 404)")
        return mode if key in path else good(path)

    return run


OTHER = ("git/trees", "status", "rules/branches", "matching-refs", "annotations")
ODD = ('[{"content": 1}]', '[{"path": 1}]')


class TestEdgeNeverRaises(unittest.TestCase):
    """Every read the edge makes."""

    def test_a_read_that_fails_or_is_junk_is_a_state(self) -> None:
        """A failed ``gh`` and a junk answer give a state, for every read."""
        reads = [(k, m) for k in (*GOOD, *OTHER) for m in ("fail", *RAW, *ODD)]
        bad = [
            f"{key} {mode!r}"
            for key, mode in reads
            if not known(cli.read_pull(answering(key, mode), "o/r", 3, parse.Gates()))
        ]
        assert_that(bad, empty())
