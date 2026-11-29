"""The parser: the only code that reads GitHub data.

It returns one state, or Unparseable. Anything it cannot map to a known value is
an ``Unparseable`` that names the input and the field. No I/O."""

import dataclasses
import re
from collections.abc import Sequence, Set

from . import states as s
from .reading import (
    Bad,
    items,
    joined,
    object_of,
    one,
    one_of,
    text_of,
    text_or_empty,
    truth,
    unparseable,
    whole,
)
from .digests import plan_digests, text_digest
from .thread import thread
from .classify import Seen, check_light, named

MERGEABLE = {
    "clean",
    "dirty",
    "blocked",
    "behind",
    "unstable",
    "has_hooks",
    "draft",
    "unknown",
}
STATES = {"open", "closed"}


EXECUTION_SECTION = re.compile(r"^## Execution\b", re.M)


CLOSES = re.compile(r"\b(?:fixes|closes|resolves) ([\w.-]+/[\w.-]+)?#(\d+)", re.I)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Texts:
    """What was read of one PR, as the text of each answer.

    Attributes:
        pull: the PR.
        comments: its comments.
        checks: the check runs of its head.
        files: the files it changes.
        tickets: the text of each ticket its body fixes.
    """

    pull: str
    comments: str
    checks: str
    files: str
    tickets: Sequence[tuple[s.Ref, str]] = ()


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Gates:
    """What the caller says of the world outside the PR.

    Attributes:
        hold: whether a hold is on.
        pressure: whether the runners are under pressure.
    """

    hold: bool = False
    pressure: bool = False


def refs(body: str, repo: str) -> Sequence[s.Ref]:
    """Read the tickets a body says it fixes.

    Args:
        body: the PR body.
        repo: ``owner/name`` of the PR, for a bare ``#N``.

    Returns:
        Each ticket once, in the order of its address.
    """
    found = {(slug or repo, int(n)) for slug, n in CLOSES.findall(body)}
    return [s.Ref(repo=r, number=n) for r, n in sorted(found)]


def holder(labels: Set[str], gates: Gates) -> str:
    """Say what holds the writes of a PR.

    Args:
        labels: its labels.
        gates: holds and pressure.

    Returns:
        ``hold label``, ``hold`` or empty.
    """
    held = {"hold label": "hold" in labels, "hold": gates.hold}
    return next((why for why, on in held.items() if on), "")


def ticket_digest(text: str) -> str:
    """Digest the body of a ticket.

    Args:
        text: the answer.

    Returns:
        The digest.

    Raises:
        Bad: when the answer is not one ticket.
    """
    return text_digest(text_or_empty(s.Source.ISSUE, one(s.Source.ISSUE, text), "body"))


def look(texts: Texts, repo: str, gates: Gates) -> Seen:
    """Read one PR's answers.

    Args:
        texts: what was read.
        repo: ``owner/name``.
        gates: holds and pressure.

    Returns:
        What the parser reads before it names the state.
    """
    pull = one(s.Source.PULL, texts.pull)
    head = object_of(s.Source.PULL, "head", pull.get("head"))
    body = text_or_empty(s.Source.PULL, pull, "body")
    labels = {
        text_of(s.Source.PULL, x, "name")
        for x in items(s.Source.PULL, "labels", pull.get("labels"))
    }
    files = [
        text_of(s.Source.FILES, f, "filename")
        for f in joined(s.Source.FILES, texts.files)
    ]
    events, said, reviews = thread(joined(s.Source.COMMENTS, texts.comments))
    handle = s.Handle(
        number=whole(s.Source.PULL, pull, "number"),
        head=text_of(s.Source.PULL, head, "sha"),
        branch=text_of(s.Source.PULL, head, "ref"),
        node=text_of(s.Source.PULL, pull, "node_id"),
        fixes=refs(body, repo),
    )
    digests = plan_digests(body)
    state = one_of(
        s.Source.PULL,
        "mergeable_state",
        text_of(s.Source.PULL, pull, "mergeable_state"),
        MERGEABLE,
    )
    return Seen(
        pr=handle,
        subject=s.Subject(
            body_digest=text_digest(body),
            plan_digest=digests[0] if digests else "",
            tickets=[(r, ticket_digest(x)) for r, x in texts.tickets],
        ),
        events=events,
        texts=said,
        reviews=reviews,
        lights=[
            (text_of(s.Source.CHECKS, c, "name"), check_light(c))
            for c in joined(s.Source.CHECKS, texts.checks)
        ],
        draft=truth(s.Source.PULL, pull, "draft"),
        conflict=state == "dirty",
        held=holder(labels, gates),
        pressed=gates.pressure,
        e2e=any(f.startswith("e2e/") for f in files) and "e2e" not in labels,
        sections={
            n
            for n, ok in (
                ("Plan", bool(digests)),
                ("Execution", bool(EXECUTION_SECTION.search(body))),
            )
            if ok
        },
        digests=digests,
    )


def pull(
    texts: Texts, repo: str, wanted: int, gates: Gates = Gates()
) -> s.PullState | s.Unparseable:
    """Read a PR into its state.

    Args:
        texts: what was read.
        repo: ``owner/name``.
        wanted: the number asked for, said in an ``Unparseable``.
        gates: holds and pressure.

    Returns:
        Its one state, or ``Unparseable``.
    """
    try:
        return named(look(texts, repo, gates))
    except Bad as bad:
        return unparseable(bad, wanted)


def open_numbers(text: str) -> Sequence[int] | s.Unparseable:
    """Read a list of PRs into their numbers.

    Args:
        text: the answer.

    Returns:
        The numbers, or ``Unparseable``.
    """
    try:
        return [whole(s.Source.LIST, x, "number") for x in joined(s.Source.LIST, text)]
    except Bad as bad:
        return unparseable(bad, 0)


def head_of(text: str) -> str:
    """Read the head sha of a PR answer, for the caller to ask for its checks.

    Args:
        text: the answer.

    Returns:
        The sha, empty when it cannot be read (``pull`` then says why).
    """
    try:
        data = one(s.Source.PULL, text)
        return text_of(
            s.Source.PULL, object_of(s.Source.PULL, "head", data.get("head")), "sha"
        )
    except Bad:
        return ""


def refs_of(text: str, repo: str) -> Sequence[s.Ref]:
    """Read the tickets a PR answer says it fixes, for the caller to read them.

    Args:
        text: the answer.
        repo: ``owner/name``.

    Returns:
        The tickets, none when the answer cannot be read (``pull`` then says why).
    """
    try:
        return refs(
            text_or_empty(s.Source.PULL, one(s.Source.PULL, text), "body"), repo
        )
    except Bad:
        return []
