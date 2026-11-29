"""The trusted comments of a PR: reviews, rulings and plan checks."""

import dataclasses
import enum
import re
from collections.abc import Sequence

from . import states as s
from .reading import Fields, one_of, refusal, text_of, text_or_empty

GRADES = {"approved", "changes needed"}


TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR"}


ASSOCIATIONS = TRUSTED | {
    "CONTRIBUTOR",
    "FIRST_TIMER",
    "FIRST_TIME_CONTRIBUTOR",
    "MANNEQUIN",
    "NONE",
}


HEADER = re.compile(r"^Independent review .* of head ([0-9a-f]{7,40}): (.+?)\s*$")


PLAN_DIGEST = re.compile(r"^Plan[ -]digest: (.*?)\s*$", re.M)


HEX = re.compile(r"[0-9a-f]+")


RULING = re.compile(r"^Ruling: (.+?)\s*$", re.M)


PLAN_CHECK = re.compile(r"^Plan check: (.+?)\s*$", re.M)


class Event(enum.Enum):
    """A trusted comment that is one of the forms, besides a review.

    Attributes:
        REVIEW: a review.
        RULING_STEPS: a ruling that gives steps.
        RULING_OWNER: a ruling that escalates.
        PLAN_OK: a plan check that passed.
        PLAN_REFUSED: a plan check that refused.
    """

    REVIEW = enum.auto()
    RULING_STEPS = enum.auto()
    RULING_OWNER = enum.auto()
    PLAN_OK = enum.auto()
    PLAN_REFUSED = enum.auto()


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class ReviewNote:
    """One review comment.

    Attributes:
        sha: the head it names, possibly abbreviated.
        plan: its grade of the Plan, None with no ``Plan:`` line.
        execution: its grade of the Execution, None with none.
        digest: the digest of the Plan it records, empty with none.
        grounds: what it says after its lines.
    """

    sha: str
    plan: str | None
    execution: str | None
    digest: str
    grounds: str


def grade_line(text: str, label: str) -> str | None:
    """Read a graded line of a review.

    Args:
        text: the comment.
        label: the line's label.

    Returns:
        The grade, None with no such line.

    Raises:
        Bad: when the grade is not one.
    """
    found = re.search(rf"^{label}: (.*?)\s*$", text, re.M)
    if found is None:
        return None
    return one_of(s.Source.COMMENTS, label, found.group(1), GRADES)


def grounds(text: str) -> str:
    """Read what a comment says after its first blank line.

    Args:
        text: the comment.

    Returns:
        The rest, stripped; empty with none.
    """
    return text.partition("\n\n")[2].strip()


def read_review(text: str) -> ReviewNote:
    """Read a comment that begins as a review.

    Args:
        text: the comment.

    Returns:
        The review.

    Raises:
        Bad: when its head or a grade cannot be read.
    """
    head = HEADER.match(text.split("\n", 1)[0])
    if head is None:
        raise refusal(s.Source.COMMENTS, "head", text.split("\n", 1)[0])
    one_of(s.Source.COMMENTS, "grade", head.group(2), GRADES)
    pinned = PLAN_DIGEST.search(text)
    digest = pinned.group(1) if pinned else ""
    if digest and not HEX.fullmatch(digest):
        raise refusal(s.Source.COMMENTS, "Plan-digest", digest)
    return ReviewNote(
        sha=head.group(1),
        plan=grade_line(text, "Plan"),
        execution=grade_line(text, "Execution") or grade_line(text, "Verdict"),
        digest=digest,
        grounds=grounds(text),
    )


def ruling(text: str) -> Event:
    """Read a ruling.

    Args:
        text: the comment.

    Returns:
        ``RULING_OWNER`` when it escalates, ``RULING_STEPS`` when it gives steps.

    Raises:
        Bad: when it has no ``Ruling:`` line or says neither.
    """
    found = RULING.search(text)
    if found is None:
        raise refusal(s.Source.COMMENTS, "Ruling", text.split("\n", 1)[0])
    words = found.group(1)
    kinds = {"escalate": Event.RULING_OWNER, "do these steps": Event.RULING_STEPS}
    for start, kind in kinds.items():
        if words.startswith(start):
            return kind
    raise refusal(s.Source.COMMENTS, "Ruling", words)


def plan_check(text: str) -> Event:
    """Read a plan check.

    Args:
        text: the comment.

    Returns:
        ``PLAN_OK`` or ``PLAN_REFUSED``.

    Raises:
        Bad: when it has no ``Plan check:`` line or says neither.
    """
    found = PLAN_CHECK.search(text)
    said = found.group(1) if found else ""
    kinds = {"ok": Event.PLAN_OK, "refused": Event.PLAN_REFUSED}
    if said not in kinds:
        raise refusal(s.Source.COMMENTS, "Plan check", said)
    return kinds[said]


def thread(
    comments: Sequence[Fields],
) -> tuple[Sequence[Event], Sequence[str], Sequence[ReviewNote]]:
    """Read the trusted comments of a PR.

    Args:
        comments: its issue comments.

    Returns:
        The events in order, what each says, and the reviews in order.
    """
    events: list[Event] = []
    texts: list[str] = []
    reviews: list[ReviewNote] = []
    forms = {
        "Independent review": None,
        "Opus ruling": ruling,
        "Plan check": plan_check,
    }
    for each in comments:
        kind = one_of(
            s.Source.COMMENTS,
            "author_association",
            text_of(s.Source.COMMENTS, each, "author_association"),
            ASSOCIATIONS,
        )
        body = text_or_empty(s.Source.COMMENTS, each, "body")
        names = [n for n in forms if body.startswith(n)]
        if kind in TRUSTED and names:
            reader = forms[names[0]]
            if reader is None:
                reviews.append(read_review(body))
            events.append(Event.REVIEW if reader is None else reader(body))
            texts.append(body)
    return events, texts, reviews
