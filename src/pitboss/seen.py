"""What the parser reads of a PR before it names the state."""

import dataclasses
import re
from collections.abc import Sequence, Set

from . import states as s
from .digests import plan_digests, text_digest
from .bad import Bad, Fields
from .fields import one_of, text_of, text_or_empty, truth, whole
from .reading import items, joined, object_of, one
from .blocking import still_open
from .lights import Light, e2e_succeeded, forms_of, lights_of, refused_by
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


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Texts:
    """What was read of one PR, as the text of each answer.

    Attributes:
        pull: the PR.
        comments: its comments.
        checks: the check runs of its head.
        files: the files it changes.
        statuses: the commit statuses of its head.
        rules: the rules of its base branch.
        blockers: each item it waits for, with that item's answer.
        tickets: the text of each ticket its body fixes.
    """

    pull: str
    comments: str
    checks: str
    files: str
    statuses: str = "[]"
    rules: str = "[]"
    blockers: Sequence[tuple[s.Ref, str]] = ()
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
    return [s.Ref(repo=r, number=n) for r, n in sorted(found)]  # noqa: SLD801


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
        e2e: whether it changes e2e files, has no e2e label and no e2e run of the
            head succeeded.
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
        refusal: what the lint said of the newest review comment, empty when it
            refused none.
        blocked: the open items it waits for.
        merge: how its base branch takes it.
    """

    pr: s.Handle
    subject: s.Subject
    events: Sequence[Event]
    texts: Sequence[str]
    reviews: Sequence[ReviewNote]
    lights: Sequence[tuple[str, Light]]
    flags: Flags
    refusal: str
    blocked: Sequence[s.Ref]
    merge: s.Merge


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
        draft=truth(s.Source.PULL, pull, "draft"),  # noqa: SLD801
        conflict=one_of(s.Source.PULL, "mergeable_state", state, MERGEABLE) == "dirty",
        held=holder(labels, gates),
        pressed=gates.pressure,
        e2e=any(f.startswith("e2e/") for f in files)
        and "e2e" not in labels
        and not e2e_succeeded(texts.checks),
        sections=sections,
        digests=digests,
    )


def subject_of(
    body: str,
    digests: Sequence[str],
    tickets: Sequence[tuple[s.Ref, str]],
    forms: Sequence[s.Form],
) -> s.Subject:
    """Say what a review records of a PR.

    Args:
        body: the PR body.
        digests: the digests of its Plan section.
        tickets: each ticket it fixes and that ticket's text.
        forms: the forms of review comment to write.

    Returns:
        The subject.
    """
    return s.Subject(
        body_digest=text_digest(body),
        plan_digest=digests[0] if digests else "",
        tickets=[(r, ticket_digest(x)) for r, x in tickets],
        forms=forms,
    )


def written_forms(texts: Texts, pull: Fields) -> Sequence[s.Form]:
    """Say which forms a review of this PR is written in.

    A draft's review grades the Plan only, which a gate must not take as the
    approval of the head, so a draft is reviewed in the queue's form alone.

    Args:
        texts: what was read.
        pull: the PR.

    Returns:
        The forms, in the order they are written.
    """
    forms = forms_of(texts.statuses)
    return forms[:1] if truth(s.Source.PULL, pull, "draft") else forms  # noqa: SLD801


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
        subject=subject_of(body, digests, texts.tickets, written_forms(texts, pull)),
        events=events,
        texts=said,
        reviews=reviews,
        lights=lights_of(texts.checks, texts.statuses),
        flags=flags_of(texts, pull, body, gates),
        refusal=refused_by(texts.statuses),
        blocked=still_open(texts.blockers),
        merge=merge_of(texts.rules),
    )


def ref_field(text: str, ref: str, field: str) -> str:
    """Read one field of the head or the base of a PR answer.

    Args:
        text: the answer.
        ref: ``head`` or ``base``.
        field: the field of that object.

    Returns:
        The text, empty when it cannot be read (``pull`` then says why).
    """
    try:
        data = one(s.Source.PULL, text)
        side = object_of(s.Source.PULL, ref, data.get(ref))
        return text_of(s.Source.PULL, side, field)
    except Bad:
        return ""


def head_of(text: str) -> str:
    """Read the head sha of a PR answer, for the caller to ask for its checks.

    Args:
        text: the answer.

    Returns:
        The sha, empty when it cannot be read.
    """
    return ref_field(text, "head", "sha")


def merge_of(rules: str) -> s.Merge:
    """Read how the base branch takes a PR.

    Args:
        rules: the rules of the branch, every page.

    Returns:
        ``QUEUE`` when a rule is the merge queue, else ``DIRECT``.
    """
    found = {text_of(s.Source.RULES, r, "type") for r in joined(s.Source.RULES, rules)}
    return s.Merge.QUEUE if "merge_queue" in found else s.Merge.DIRECT


def base_of(text: str) -> str:
    """Read the base branch of a PR answer, for the caller to ask for its rules.

    Args:
        text: the answer.

    Returns:
        The branch, empty when it cannot be read.
    """
    return ref_field(text, "base", "ref")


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
