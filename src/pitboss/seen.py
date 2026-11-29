"""What the parser reads of a PR before it names the state."""

import dataclasses
import enum
import re
from collections.abc import Mapping, Sequence, Set

from . import states as s
from .digests import plan_digests, text_digest
from .bad import Bad, Fields
from .fields import one_of, text_of, text_or_empty, truth, whole
from .reading import items, joined, object_of, one
from .thread import Event, ReviewNote, thread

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
EXECUTION_SECTION = re.compile(r"^## Execution\b", re.M)
CLOSES = re.compile(r"\b(?:fixes|closes|resolves) ([\w.-]+/[\w.-]+)?#(\d+)", re.I)

GREEN = {"success", "neutral", "skipped"}
PENDING = {"queued", "in_progress", "waiting", "pending", "requested"}
RED = {
    "failure",
    "cancelled",
    "timed_out",
    "action_required",
    "stale",
    "startup_failure",
}


class Light(enum.Enum):
    """What a check run says.

    Attributes:
        GREEN: passed.
        RED: failed.
        PENDING: not finished.
    """

    GREEN = enum.auto()
    RED = enum.auto()
    PENDING = enum.auto()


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


def check_light(check: Mapping[str, object]) -> Light:
    """Say what a check run says.

    Args:
        check: a check run.

    Returns:
        Its light.
    """
    status = one_of(
        s.Source.CHECKS,
        "status",
        text_of(s.Source.CHECKS, check, "status"),  # noqa: SLD801
        PENDING | {"completed"},
    )
    if status != "completed":
        return Light.PENDING
    said = text_of(s.Source.CHECKS, check, "conclusion")  # noqa: SLD801
    one_of(s.Source.CHECKS, "conclusion", said, GREEN | RED)
    return Light.GREEN if said in GREEN else Light.RED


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
    """
    return text_digest(text_or_empty(s.Source.ISSUE, one(s.Source.ISSUE, text), "body"))


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Flags:
    """What a PR says about itself.

    Attributes:
        draft: whether it is a draft.
        conflict: whether it conflicts.
        held: what holds its writes, empty with nothing.
        pressed: whether the runner pressure withholds its writes but the undraft.
        e2e: whether it changes e2e files and has no e2e label.
        sections: the names of the sections the body has.
        digests: the Plan digests a review may record.
    """

    draft: bool
    conflict: bool
    held: str
    pressed: bool
    e2e: bool
    sections: Set[str]
    digests: Sequence[str]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Seen:
    """What the parser reads of a PR before it names the state.

    Attributes:
        pr: its handle.
        subject: what a review records.
        events: the trusted comments that are forms, oldest first.
        texts: what each event says, as written, in the same order.
        reviews: its reviews, oldest first.
        lights: each check run, its name and what it says.
        flags: what it says about itself.
    """

    pr: s.Handle
    subject: s.Subject
    events: Sequence[Event]
    texts: Sequence[str]
    reviews: Sequence[ReviewNote]
    lights: Sequence[tuple[str, Light]]
    flags: Flags


def handle_of(pull: Fields, body: str, repo: str) -> s.Handle:
    """Read the handle of a PR.

    Args:
        pull: the PR.
        body: its body.
        repo: ``owner/name``.

    Returns:
        Its handle.
    """
    head = object_of(s.Source.PULL, "head", pull.get("head"))
    return s.Handle(
        number=whole(s.Source.PULL, pull, "number"),
        head=text_of(s.Source.PULL, head, "sha"),  # noqa: SLD801
        branch=text_of(s.Source.PULL, head, "ref"),  # noqa: SLD801
        node=text_of(s.Source.PULL, pull, "node_id"),  # noqa: SLD801
        fixes=refs(body, repo),
    )


def sections_of(body: str, digests: Sequence[str]) -> Set[str]:
    """Say which sections a body has.

    Args:
        body: the PR body.
        digests: the digests of its Plan section, none without one.

    Returns:
        The names of the sections it has.
    """
    found = {"Plan": bool(digests), "Execution": bool(EXECUTION_SECTION.search(body))}
    return {n for n, ok in found.items() if ok}


def lights_of(text: str) -> Sequence[tuple[str, Light]]:
    """Read each check run of a head.

    Args:
        text: the answer.

    Returns:
        Each check's name and what it says.
    """
    return [
        (text_of(s.Source.CHECKS, c, "name"), check_light(c))  # noqa: SLD801
        for c in joined(s.Source.CHECKS, text)
    ]


def labels_of(pull: Fields) -> Set[str]:
    """Read the labels of a PR.

    Args:
        pull: the PR.

    Returns:
        Their names.
    """
    return {
        text_of(s.Source.PULL, x, "name")  # noqa: SLD801
        for x in items(s.Source.PULL, "labels", pull.get("labels"))
    }


def files_of(text: str) -> Sequence[str]:
    """Read the files a PR changes.

    Args:
        text: the answer.

    Returns:
        Their names.
    """
    return [
        text_of(s.Source.FILES, f, "filename") for f in joined(s.Source.FILES, text)
    ]


def flags_of(texts: Texts, pull: Fields, body: str, gates: Gates) -> Flags:
    """Read what a PR says about itself.

    Args:
        texts: what was read.
        pull: the PR.
        body: its body.
        gates: holds and pressure.

    Returns:
        Its flags.
    """
    labels = labels_of(pull)
    files = files_of(texts.files)
    state = text_of(s.Source.PULL, pull, "mergeable_state")
    digests = plan_digests(body)
    sections = sections_of(body, digests)
    return Flags(
        draft=truth(s.Source.PULL, pull, "draft"),
        conflict=one_of(s.Source.PULL, "mergeable_state", state, MERGEABLE) == "dirty",
        held=holder(labels, gates),
        pressed=gates.pressure,
        e2e=any(f.startswith("e2e/") for f in files) and "e2e" not in labels,
        sections=sections,
        digests=digests,
    )


def subject_of(
    body: str, digests: Sequence[str], tickets: Sequence[tuple[s.Ref, str]]
) -> s.Subject:
    """Say what a review records of a PR.

    Args:
        body: the PR body.
        digests: the digests of its Plan section.
        tickets: each ticket it fixes and that ticket's text.

    Returns:
        The subject.
    """
    return s.Subject(
        body_digest=text_digest(body),
        plan_digest=digests[0] if digests else "",
        tickets=[(r, ticket_digest(x)) for r, x in tickets],
    )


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
    body = text_or_empty(s.Source.PULL, pull, "body")
    events, said, reviews = thread(joined(s.Source.COMMENTS, texts.comments))
    digests = plan_digests(body)
    return Seen(
        pr=handle_of(pull, body, repo),
        subject=subject_of(body, digests, texts.tickets),
        events=events,
        texts=said,
        reviews=reviews,
        lights=lights_of(texts.checks),
        flags=flags_of(texts, pull, body, gates),
    )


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
