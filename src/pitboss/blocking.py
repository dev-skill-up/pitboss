"""Stated dependencies: what a PR or a ticket cannot be worked on until.

A text states one in a wording of the closed type ``Wording`` (found on the open
tickets of bats-lang, pitboss#559). ``PHRASES`` has a row for each: the pattern
that finds it and, as its ``clause`` group, the words it says the dependency in.
Every item the clause names is waited for. No other text states one.
"""

import re
from collections.abc import Iterable, Mapping, Sequence, Set
from typing import Final

from . import facet_types as fc
from . import handles
from .bad import Bad
from .fields import one_of, text_of
from .kinds import Source
from .reading import one

# A wording that is a sentence of its own: it opens the text, a line (past a list
# marker or a heading mark) or a sentence.
LEAD = r"(?:^|[.;:!?]\s+)(?:\d+[.)]\s+)?[^\w\n]*"
REST = r"(?P<clause>[^\n]*)"
ADDRESS = re.compile(r"(?:(?P<owner>[\w.-]+)/)?(?P<name>[\w.-]*)#(?P<number>\d+)")
BETWEEN = re.compile(r"(?:[\s,&]|and|or)+")
NOTE = re.compile(r"\([^()]*\)")
SENTENCE_END = re.compile(r"\.\s+(?=[A-Z])|;(?![^()]*\))")
# Words that are no condition: nothing, an earlier sentence (that, it), a quote.
NOTHING = re.compile(r"\W*(?:nothing|that|it|this|those|them)\b|.*\"\W*$", re.I)
STATES = {"open", "closed"}


def after(phrase: str) -> re.Pattern[str]:
    """Make the pattern of a wording that opens a sentence, then says what it waits for.

    Args:
        phrase: the words, as a pattern.

    Returns:
        The pattern, whose ``clause`` is the rest of the line.
    """
    return re.compile(f"{LEAD}{phrase}\\b{REST}", re.I | re.M)


def anywhere(phrase: str) -> re.Pattern[str]:
    """Make the pattern of a wording that says what it waits for wherever it stands.

    Args:
        phrase: the words, as a pattern; specific enough to mean it anywhere.

    Returns:
        The pattern, whose ``clause`` is the rest of the line.
    """
    return re.compile(f"{phrase}\\b{REST}", re.I | re.M)


PHRASES: Final[Mapping[fc.Wording, re.Pattern[str]]] = {
    fc.Wording.CANNOT_BE_WORKED_ON_UNTIL: anywhere(
        r"(?:cannot|can't|can not) be worked on until"
    ),
    fc.Wording.UNTIL_CANNOT_BE_WORKED_ON: re.compile(
        rf"{LEAD}until\b(?P<clause>[^.\n]*?),? (?:this ticket|it) cannot be worked on",
        re.I | re.M,
    ),
    fc.Wording.DEPENDS_ON: after("depends on"),
    fc.Wording.DEPENDENCY: re.compile(rf"{LEAD}dependency:{REST}", re.I | re.M),
    fc.Wording.WORKED_AFTER: after("worked after"),
    fc.Wording.DO_AFTER: after("do, after"),
    fc.Wording.NOT_STARTED_WHILE: anywhere("not started while"),
    fc.Wording.NOT_STARTED_BEFORE: anywhere("not started before"),
    fc.Wording.NOT_STARTED_UNTIL: anywhere("not started until"),
    fc.Wording.NOT_BEFORE: after("not before"),
    fc.Wording.WAITS_FOR: after("waits? for"),
    fc.Wording.BLOCKED_BY: after("blocked by"),
    fc.Wording.BLOCKED_ON: after("blocked on"),
    fc.Wording.BLOCKED_UNTIL: after("blocked until"),
    fc.Wording.HELD_BY: re.compile(
        rf"(?:\b(?:is|are) held by|{LEAD}held by)\b{REST}", re.I | re.M
    ),
    fc.Wording.ONCE_MERGED: re.compile(
        r"\bonce\s+(?P<clause>[^.\n]*?#\d+\b[^.\n]*?\bhas merged)", re.I | re.M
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
        text: the text.
        found: the match of the wording.

    Returns:
        The rest of its sentence or of its part of one (up to a semicolon that is
        not in parentheses); a wording that stands alone as a heading has the
        paragraph after it.
    """
    said = found["clause"]
    paragraph = text[slice(found.end(), None)].strip().split("\n\n")[0]
    return SENTENCE_END.split(said if said.strip() else paragraph)[0]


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
    plain = gap
    while NOTE.search(plain):
        plain = NOTE.sub("", plain)
    return BETWEEN.fullmatch(plain) is not None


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
    for each in ADDRESS.finditer(clause):
        number = int(each["number"])
        elsewhere = named.get(number, repo)
        follows = ended >= 0 and listed(clause[slice(ended, each.start())])
        full = f"{each['owner'] or owner}/{each['name']}"
        current = full if each["name"] else current if follows else elsewhere
        out.add((current, number))
        ended = each.end()
    return [handles.Ref(repo=r, number=n) for r, n in sorted(out)]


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
    found = [
        clause_of(text, each).strip().rstrip(".")
        for wording, pattern in PHRASES.items()
        if wording in PROSE
        for each in pattern.finditer(text)
    ]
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
    return ordered(
        r
        for pattern in PHRASES.values()
        for each in pattern.finditer(text)
        for r in refs_in(clause_of(text, each), repo, named)
    )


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


def read_of(answers: Mapping[handles.Ref, str], ref: handles.Ref) -> str:
    """Take the issue answer of an item a ticket names.

    Args:
        answers: what was read.
        ref: the item.

    Returns:
        Its answer.

    Raises:
        Bad: when it was not read.
    """
    found = answers.get(ref)
    if found is None:
        raise Bad(Source.ISSUE, "blockers", f"{ref.repo}#{ref.number}")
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
