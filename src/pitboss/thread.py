"""The trusted comments of a PR: reviews, rulings and plan checks."""

import dataclasses
import enum
import re
from collections.abc import Sequence, Set

from .kinds import Source
from .bad import Bad, Fields
from .marks import checked_plan
from .fields import COMMENT_TEXT, COMMENT_TEXT_OR_EMPTY, one_of, text_of

GRADE = re.compile(r"(approved|changes needed)(?:\s*(?:\(.*\)|[,;:.].*))?")


TRUSTED = {"OWNER", "MEMBER", "COLLABORATOR"}


ASSOCIATIONS = TRUSTED | {
    "CONTRIBUTOR",
    "FIRST_TIMER",
    "FIRST_TIME_CONTRIBUTOR",
    "MANNEQUIN",
    "NONE",
}


HEADER = re.compile(r"^Independent review .* of head ([0-9a-f]{7,40}): (.+?)\s*$")


OLD_HEADER = re.compile(r"^Verdict: (.+?)\.? Reviewed head ([0-9a-f]{7,40})\.?\s*$")


HEX = re.compile(r"[0-9a-f]+")


RULING = re.compile(r"^Ruling: (.+?)\s*$", re.M)


RULING_HEAD = re.compile(r"Opus ruling at head ([0-9a-f]{7,40})")


BODY_DIGEST = re.compile(r"^Body: ([0-9a-f]+)\s*$", re.M)


STEPS = re.compile(r"^Steps: (.+?)\s*$", re.M)


PLAN_CHECK = re.compile(r"^Plan check: (.+?)\s*$", re.M)


PLAN_SAID = re.compile(r"(ok|refused)(?:\s*(?:\(.*\)|[,;:.].*))?")


class Event(enum.Enum):
    """A trusted comment that is one of the forms, besides a review.

    Attributes:
        REVIEW: a review.
        RULING_STEPS: a ruling that gives steps.
        RULING_OWNER: a ruling that escalates.
        STEPS_DONE: the worker says the steps of the ruling are done.
        PLAN_OK: a plan check that passed.
        PLAN_REFUSED: a plan check that refused.
        GATE_APPROVED: a review in the form of a gate, approving.
        GATE_OTHER: a review in the form of a gate, not approving.
    """

    REVIEW = enum.auto()
    RULING_STEPS = enum.auto()
    RULING_OWNER = enum.auto()
    STEPS_DONE = enum.auto()
    PLAN_OK = enum.auto()
    PLAN_REFUSED = enum.auto()
    GATE_APPROVED = enum.auto()
    GATE_OTHER = enum.auto()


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


def grade_of(field: str, said: str) -> str:
    """Read a grade, with or without a qualifier after it.

    Args:
        field: the line it is on.
        said: what the line says.

    Returns:
        ``approved`` or ``changes needed``.

    Raises:
        Bad: when it is neither.
    """
    found = GRADE.fullmatch(said)
    if found is None:
        raise Bad(Source.COMMENTS, field, said)
    return found.group(1)


def grade_line(text: str, label: str) -> str | None:
    """Read a graded line of a review.

    Args:
        text: the comment.
        label: the line's label.

    Returns:
        The grade, None with no such line.

    """
    found = re.search(rf"^{label}: (.*?)\s*$", text, re.M)
    if found is None:
        return None
    return grade_of(label, found.group(1))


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
    first = text.split("\n", 1)[0]
    if head := HEADER.match(first):
        sha, said = head[1], head[2]
    elif old := OLD_HEADER.match(first):
        sha, said = old[2], old[1]
    else:
        raise Bad(Source.COMMENTS, "head", first)
    grade_of("grade", said)
    digest = checked_plan(text)
    if digest and not HEX.fullmatch(digest):
        raise Bad(Source.COMMENTS, "Plan-digest", digest)
    return ReviewNote(
        sha=sha,
        plan=grade_line(text, "Plan"),
        execution=grade_line(text, "Execution") or grade_line(text, "Verdict"),
        digest=digest,
        grounds=grounds(text),
    )


def ruling_words(text: str) -> str:
    """Read what a ruling says: its ``Ruling:`` line, else its ``Steps:`` line.

    Args:
        text: the comment.

    Returns:
        The words, empty with neither line.
    """
    found = RULING.search(text) or STEPS.search(text)
    return found.group(1) if found else ""


def ruling_marks(text: str) -> tuple[str, str]:
    """Read the head and the body digest a ruling names.

    Args:
        text: the comment.

    Returns:
        The head and the body digest, each empty when the ruling names none.
    """
    head = RULING_HEAD.match(text)
    body = BODY_DIGEST.search(text)
    return (head.group(1) if head else "", body.group(1) if body else "")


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
    if found is None and STEPS.search(text):
        return Event.RULING_STEPS
    if found is None:
        raise Bad(Source.COMMENTS, "Ruling", text.split("\n", 1)[0])
    words = found.group(1)
    kinds = {"escalate": Event.RULING_OWNER, "do these steps": Event.RULING_STEPS}
    for start, found_kind in kinds.items():
        if words.startswith(start):
            return found_kind
    raise Bad(Source.COMMENTS, "Ruling", words)


def steps_done(text: str) -> Event:
    """Read the comment that says the steps of a ruling are done.

    Args:
        text: the comment.

    Returns:
        ``STEPS_DONE``.
    """
    return Event.STEPS_DONE


def plan_check(text: str) -> Event:
    """Read a plan check.

    Args:
        text: the comment.

    Returns:
        ``PLAN_OK`` or ``PLAN_REFUSED``.

    Raises:
        Bad: when its ``Plan check:`` line has no value or says neither.
    """
    found = PLAN_CHECK.search(text)
    said = found.group(1) if found else ""
    word = PLAN_SAID.fullmatch(said)
    if word is None:
        raise Bad(Source.COMMENTS, "Plan check", said)
    return {"ok": Event.PLAN_OK, "refused": Event.PLAN_REFUSED}[word.group(1)]


def gate_review(text: str) -> Event:
    """Read a review in the form of a gate.

    Args:
        text: the comment.

    Returns:
        ``GATE_APPROVED`` when its one verdict line approves, else ``GATE_OTHER``.
    """
    lines = text.split("\n")
    return Event.GATE_APPROVED if "Verdict: approved" in lines else Event.GATE_OTHER


def association_of(each: Fields) -> str:
    """Read how a comment's author is tied to the repository.

    Args:
        each: an issue comment.

    Returns:
        Its ``author_association``.
    """
    return one_of(
        Source.COMMENTS,
        "author_association",
        COMMENT_TEXT(each, "author_association"),
        ASSOCIATIONS,
    )


def login_of(each: Fields) -> str:
    """Read who wrote a comment.

    Args:
        each: an issue comment.

    Returns:
        Its author's login, empty when it has no ``user``: such a comment is not
        trusted by access, as before pitboss#592 (keyword: trust).

    Raises:
        Bad: when its ``user`` is not an object with a login.
    """
    user = each.get("user")
    if user is None:
        return ""
    if not isinstance(user, dict):
        raise Bad(Source.COMMENTS, "user", user)
    return text_of(Source.COMMENTS, user, "login")


def trusted(each: Fields, writers: Set[str]) -> bool:
    """Say whether a comment's author is trusted.

    Args:
        each: an issue comment.
        writers: the authors with write access.

    Returns:
        Whether its association or its author's access trusts it.
    """
    return association_of(each) in TRUSTED or login_of(each) in writers


def trusted_bodies(comments: Sequence[Fields], writers: Set[str]) -> Sequence[str]:
    """Read the text of every comment by a trusted author.

    Args:
        comments: the issue comments.
        writers: the authors with write access (keyword: trust).

    Returns:
        Their texts, in order.
    """
    return [
        COMMENT_TEXT_OR_EMPTY(each, "body")
        for each in comments
        if trusted(each, writers)
    ]


def comment_form(each: Fields, writers: Set[str]) -> tuple[str, str] | None:
    """Pick the trusted comments that are one of the forms.

    Args:
        each: an issue comment.
        writers: the authors with write access (keyword: trust).

    Returns:
        The form's name and the comment text, None for any other comment.
    """
    body = COMMENT_TEXT_OR_EMPTY(each, "body")
    names = [n for n in FORMS if body.startswith(n)]
    return (names[0], body) if trusted(each, writers) and names else None


def review_event(text: str) -> Event:
    """Name the event of a review comment; its body is read by ``read_review``.

    Args:
        text: unused.

    Returns:
        ``Event.REVIEW``.
    """
    return Event.REVIEW


FORMS = {
    "Independent review": review_event,
    "Verdict:": review_event,
    "Opus ruling": ruling,
    "Ruling steps done": steps_done,
    "Plan check\nPlan check:": plan_check,
    "## Adversarial review": gate_review,
}


def thread(
    comments: Sequence[Fields], writers: Set[str]
) -> tuple[Sequence[Event], Sequence[str], Sequence[ReviewNote]]:
    """Read the trusted comments of a PR from its newest ruling steps done on.

    Done steps answer the checks before them (pitboss#617, keyword: steps-done).

    Args:
        comments: its issue comments.
        writers: the authors with write access (keyword: trust).

    Returns:
        The events in order, what each says, and the reviews in order.
    """
    every = [f for f in (comment_form(c, writers) for c in comments) if f is not None]
    done = [i for i, (n, _) in enumerate(every) if FORMS[n] is steps_done]
    start = max(done, default=0)
    found = every[start:]
    reviews = [read_review(b) for n, b in found if FORMS[n] is review_event]
    events = [FORMS[n](b) for n, b in found]
    return events, [b for _, b in found], reviews
