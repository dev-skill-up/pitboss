"""Stated dependencies: what a PR or a ticket cannot be worked on until.

A text states one in a wording of the closed type ``Wording`` (found on the open
tickets of bats-lang, pitboss#559). ``PHRASES`` has a row for each: the pattern
that finds it and, as its ``clause`` group, the words it says the dependency in.
Every item the clause names is waited for, but for those named in a note in
parentheses right after an item, which explains that item (pitboss#755). No other
text states one.

A dependency is a field (pitboss#597): a wording that opens a line or a sentence
of the text's own prose, read once by ``fields``. A wording inside a sentence
(after a colon, a semicolon or other words), in a code block or a code span, in a
table row or a quote, or in a clause that takes it back, is ordinary text.
"""

import re
from collections.abc import Iterable, Mapping, Sequence, Set
from typing import Final

from . import facet_types as fc
from . import handles
from . import prose
from .bad import Bad
from .fields import one_of, text_of
from .kinds import Source
from .reading import one

# A wording that is a sentence of its own: it opens the text, a line (past a list
# marker, a heading mark or emphasis) or a sentence; not a clause after a colon or
# a semicolon, which may quote another's words (pitboss#597).
LEAD = r"(?:^|[.!?]\s+)(?:\d+[.)]\s+)?[^\w\n]*"
# The work a sentence that opens with "cannot be worked on" or "not started" is
# about: "This ticket is not started while", "It cannot be worked on until".
SUBJECT = r"(?:(?:this(?:\s+\w+)?|it)(?:\s+(?:is|also|still))*\s+)?"
# Words that take back what a clause names: it is not needed, or only if it is;
# read in the words that say what the item is to this one, up to the first colon,
# comma, parenthesis or semicolon (what follows says more of it, pitboss#649).
TAKEN_BACK = re.compile(r"\b(?:not|no longer|unless|if)\b|n't\b", re.I)
PART = re.compile(r"[:,(;]")
REST = r"(?P<clause>[^\n]*)"
ADDRESS = re.compile(r"(?:(?P<owner>[\w.-]+)/)?(?P<name>[\w.-]*)#(?P<number>\d+)")
# An item and the opening of a note right after it, past any emphasis: the note
# explains the item. A note after other words may name what is waited for, as in
# "while the step is missing (quire#1104 not merged)" (pitboss#755).
EXPLAINED = re.compile(rf"{ADDRESS.pattern}[\s*_`]*\(")
BETWEEN = re.compile(r"(?:[\s,&]|and|or)+")
NOTE = re.compile(r"\([^()]*\)")
SENTENCE_END = re.compile(r"\.\s+(?=[A-Z])|;(?![^()]*\))")
# Words that are no condition: nothing, an earlier sentence (that, it), a quote.
NOTHING = re.compile(r"\W*(?:nothing|that|it|this|those|them)\b|.*\"\W*$", re.I)
STATES = {"open", "closed"}


def opening(words: str) -> re.Pattern[str]:
    """Make the pattern of words that open a line or a sentence.

    Args:
        words: the words, as a pattern.

    Returns:
        The pattern.
    """
    return re.compile(f"{LEAD}{words}", re.I | re.M)


def after(phrase: str) -> re.Pattern[str]:
    """Make the pattern of a wording that opens a sentence, then says what it waits for.

    Args:
        phrase: the words, as a pattern.

    Returns:
        The pattern, whose ``clause`` is the rest of the line.
    """
    return opening(f"{phrase}\\b{REST}")


PHRASES: Final[Mapping[fc.Wording, re.Pattern[str]]] = {
    fc.Wording.CANNOT_BE_WORKED_ON_UNTIL: after(
        rf"{SUBJECT}(?:cannot|can't|can not) be worked on until"
    ),
    fc.Wording.UNTIL_CANNOT_BE_WORKED_ON: opening(
        r"until\b(?P<clause>[^.\n]*?),? (?:this ticket|it) cannot be worked on"
    ),
    fc.Wording.DEPENDS_ON: after("depends on"),
    fc.Wording.DEPENDENCY: opening(f"dependency:{REST}"),
    fc.Wording.WORKED_AFTER: after("worked after"),
    fc.Wording.DO_AFTER: after("do, after"),
    fc.Wording.NOT_STARTED_WHILE: after(f"{SUBJECT}not started while"),
    fc.Wording.NOT_STARTED_BEFORE: after(f"{SUBJECT}not started before"),
    fc.Wording.NOT_STARTED_UNTIL: after(f"{SUBJECT}not started until"),
    fc.Wording.NOT_BEFORE: after("not before"),
    fc.Wording.WAITS_FOR: after("waits? for"),
    fc.Wording.BLOCKED_BY: after("blocked by"),
    fc.Wording.BLOCKED_ON: after("blocked on"),
    fc.Wording.BLOCKED_UNTIL: after("blocked until"),
    fc.Wording.HELD_BY: after("held by"),
    fc.Wording.ONCE_MERGED: opening(
        r"once\s+(?P<clause>[^.\n]*?#\d+\b[^.\n]*?\bhas merged)"
    ),
}


# The wordings whose words, with no item in them, are a condition. Not "Dependency:"
# (it also says one already met), "Worked after" (it follows what an earlier wording
# said) and "held by" (it says what holds a thing, as often as what holds the ticket).
PROSE: Final[Set[fc.Wording]] = set(fc.Wording) - {
    fc.Wording.DEPENDENCY,
    fc.Wording.WORKED_AFTER,
    fc.Wording.HELD_BY,
}


def clause_of(text: str, found: re.Match[str]) -> str:
    """Take the words a wording says its dependency in.

    Args:
        text: the text, its code spans as they are.
        found: the match of the wording, in the text with its spans blanked.

    Returns:
        The rest of its sentence or of its part of one (up to a semicolon that is
        not in parentheses); a wording that stands alone as a heading has the
        paragraph after it.
    """
    said = text[slice(found.start("clause"), found.end("clause"))]
    paragraph = text[slice(found.end(), None)].strip().split("\n\n")[0]
    return SENTENCE_END.split(said if said.strip() else paragraph)[0]


def unnoted(text: str) -> str:
    """Take the words of a text outside its notes in parentheses.

    Args:
        text: the text.

    Returns:
        It, with each note, nested or not, removed.
    """
    plain = text
    while NOTE.search(plain):
        plain = NOTE.sub("", plain)
    return plain


def own_part(clause: str) -> str:
    """Take the words of a clause that say what its item is to the text's own item.

    Args:
        clause: the clause.

    Returns:
        Its words past any leading marks, up to its first colon, comma,
        parenthesis or semicolon.
    """
    return PART.split(clause.lstrip(" :*_-"), maxsplit=1)[0]


def fields(text: str) -> Sequence[tuple[fc.Wording, str]]:
    """Read the fields of a text once: each wording and the clause it states.

    Args:
        text: a body or a comment.

    Returns:
        Each field's wording and clause, in the order of ``PHRASES``; none is
        found in what the text quotes (``prose``), though a clause keeps its code
        spans, which name what it is about, and a clause that takes its item back
        ("is not needed unless", pitboss#609) is none.
    """
    kept = prose.blanked(text, [prose.FENCE, prose.ROW])
    plain = prose.blanked(kept, [prose.SPAN])
    found = [
        (wording, clause_of(kept, each))
        for wording, pattern in PHRASES.items()
        for each in pattern.finditer(plain)
    ]
    return [(w, c) for w, c in found if not TAKEN_BACK.search(own_part(c))]


def named_in(text: str, repo: str) -> Mapping[int, str]:
    """Say which repository a text means by a number it names in full elsewhere.

    Args:
        text: the whole text.
        repo: ``owner/name`` of the text.

    Returns:
        For each number the text names with one repository (``name#N``), that
        repository; a number it names with two is left out.
    """
    owner = repo.split("/")[0]
    seen: dict[int, set[str]] = {}
    for each in ADDRESS.finditer(text):
        if each["name"]:
            at = f"{each['owner'] or owner}/{each['name']}"
            seen.setdefault(int(each["number"]), set()).add(at)
    return {n: next(iter(rs)) for n, rs in seen.items() if len(rs) == 1}


def listed(gap: str) -> bool:
    """Say whether what lies between two items makes them one list.

    Args:
        gap: the text between them.

    Returns:
        Whether it is only commas, ``and``, ``or`` and notes in parentheses.
    """
    return BETWEEN.fullmatch(unnoted(gap)) is not None


def items_in(clause: str) -> Sequence[re.Match[str]]:
    """Find the addresses in a clause that are items of it.

    Args:
        clause: the words.

    Returns:
        The match of each address, but for those in a note that explains an item:
        one, still open where the address starts, that opened right after an item.
    """
    return [
        each
        for each in ADDRESS.finditer(clause)
        if not EXPLAINED.search(unnoted(clause[: each.start()]))
    ]


def refs_in(clause: str, repo: str, named: Mapping[int, str]) -> Sequence[handles.Ref]:
    """Read the items a clause names.

    A bare ``#N`` is an item of the repository of the text, unless it follows an
    item in a list (``bats-lang/bats#276, #284 and #285``), which is of that
    one, or the text names the number in full elsewhere.

    Args:
        clause: the words.
        repo: ``owner/name`` of the text.
        named: the repository the text means by each number it names in full.

    Returns:
        Each item once, in the order of its address.
    """
    owner = repo.split("/")[0]
    out: set[tuple[str, int]] = set()
    current = repo
    ended = -1
    for each in items_in(clause):
        number = int(each["number"])
        elsewhere = named.get(number, repo)
        follows = ended >= 0 and listed(clause[slice(ended, each.start())])
        full = f"{each['owner'] or owner}/{each['name']}"
        current = full if each["name"] else current if follows else elsewhere
        out.add((current, number))
        ended = each.end()
    return [handles.ticket_ref(r, n) for r, n in sorted(out)]


def ordered(refs: Iterable[handles.Ref]) -> Sequence[handles.Ref]:
    """Put items in the order of their address, each once.

    Args:
        refs: the items.

    Returns:
        The items.
    """
    return sorted(set(refs), key=lambda r: (r.repo, r.number))


def conditions(text: str) -> Sequence[str]:
    """Read the dependencies a text states in words that name no item.

    Args:
        text: a body.

    Returns:
        The words of each, once, in order; "nothing" is no condition.
    """
    found = [c.strip().rstrip(".") for w, c in fields(text) if w in PROSE]
    return list(
        dict.fromkeys(
            c for c in found if c and not NOTHING.match(c) and not ADDRESS.search(c)
        )
    )


def stated(text: str, repo: str) -> Sequence[handles.Ref]:
    """Read the items a text says it cannot be worked on until.

    Args:
        text: a body or a comment.
        repo: ``owner/name`` for a bare ``#N``.

    Returns:
        Each item once, in the order of its address.
    """
    named = named_in(text, repo)
    return ordered(r for _, c in fields(text) for r in refs_in(c, repo, named))


def still_open(items: Sequence[tuple[handles.Ref, str]]) -> Sequence[handles.Ref]:
    """Say which of the items waited for are still open.

    Args:
        items: each item and its issue answer.

    Returns:
        The items that are open.
    """
    return [
        r
        for r, text in items
        if one_of(
            Source.ISSUE,
            "state",
            text_of(Source.ISSUE, one(Source.ISSUE, text), "state"),
            STATES,
        )
        == "open"
    ]


def items_of(said: Sequence[str], repo: str) -> Sequence[handles.Ref]:
    """Read the items of ``--on``: ``owner/name#n``, or ``#n`` in the repository.

    Args:
        said: what the caller wrote.
        repo: ``owner/name`` for a bare ``#n``.

    Returns:
        The items.
    """
    return [r for x in said for r in stated(f"cannot be worked on until {x}", repo)]


def read_of(
    answers: Mapping[handles.Ref, str], ref: handles.Ref, field: str = "blockers"
) -> str:
    """Take the answer read for an item a ticket names, or for the ticket.

    Args:
        answers: what was read.
        ref: the item.
        field: what the answer is, named when it was not read.

    Returns:
        Its answer.

    Raises:
        Bad: when it was not read.
    """
    found = answers.get(ref)
    if found is None:
        raise Bad(Source.ISSUE, field, f"{ref.repo}#{ref.number}")
    return found


def open_among(
    answers: Mapping[handles.Ref, str], refs: Sequence[handles.Ref]
) -> Sequence[handles.Ref]:
    """Say which of the items a ticket names are open.

    Args:
        answers: the issue answer of each item.
        refs: the items.

    Returns:
        The ones that are open.
    """
    return still_open([(r, read_of(answers, r)) for r in refs])
