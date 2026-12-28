"""The items of a clause: which of the addresses it names are waited for.

The items are the clause's list (pitboss#758): the first address it names, and each
address that a word or a mark of a list joins to the item before it ("a#1 (a note),
#2 is merged and b#3"). Everything else in the clause is explanation, and an address
in it is no item: a note in parentheses, what follows a colon, what follows a
sentence's end, and what follows a word that explains ("which", "so", "from"). The
words of a list are the closed set below.
"""

import re
from collections.abc import Sequence

ADDRESS = re.compile(r"(?:(?P<owner>[\w.-]+)/)?(?P<name>[\w.-]*)#(?P<number>\d+)")
# The words and marks of a list of items: ``LINK`` joins an item to the one
# before it; ``BEFORE`` is what may stand between the link and the address.
# A sentence, a colon or a note that is still open ends the ``WORDS`` that say what
# an item is waited for ("is merged", "part 2").
LINK = r"(?:[,&/+]|\b(?:and|or|then|plus|as well as|together with|along with)\b)"
AGAIN = r"\b(?:on|for|by|until|after|before)\b"
BEFORE = rf"(?:[\s*_`\[]|{AGAIN}|\b(?:the|then|also|PR|pull request|ticket|issue)\b)*"
WORDS = r"(?:[^:;.(]|\.(?!\s))*"
# Two items are joined by a link right before the second ("(and b#2" too), or by a
# colon that ends a member with no address ("and on every dependent: b#2, c#3").
JOINED = re.compile(
    rf"\s*|{WORDS}\(?\s*{LINK}{BEFORE}|{WORDS}\b(?:and|or)\s+{AGAIN}{WORDS}:{BEFORE}",
    re.I,
)
# What opens an explanation: a cause anywhere, and, once an item is named, a word
# that says more of it. "then" says what happens next unless an item follows it.
CAUSE = re.compile(r",\s*(?:and\s+)?(?:so|because|since|as(?!\s+well))\b", re.I)
MORE = re.compile(
    rf"(?:,|\band|\bor)\s*(?:which|whose|where|from|then(?!{BEFORE}$))\b", re.I
)
# A note before a colon explains what the colon opens when it opens the clause
# "(worked after they merge):" or when the list, or nothing, follows the colon
# "the callers (p2; #9 was closed):". Else it may name the item, as in "lacks the step
# (#4 not merged): the lint needs it".
EXPLAINER = r"\([^()]*\)[\s*_`]*:"
STARTS = rf"{BEFORE}(?:(?:[-+]|\d+[.)])\s+)?{BEFORE}(?:$|{ADDRESS.pattern})"
PREFACE = re.compile(
    rf"[^\w(]*{EXPLAINER}|(?:[^(#]|\([^()#]*\))*{EXPLAINER}(?={STARTS})", re.I
)
ROW = re.compile(r"\n\s*(?:[-*+]|\d+[.)])\s")
BETWEEN = re.compile(r"(?:[\s,&]|and|or)+")
NOTE = re.compile(r"\([^()]*\)")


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


def listed(gap: str) -> bool:
    """Say whether what lies between two items makes them one list.

    Args:
        gap: the text between them.

    Returns:
        Whether it is only commas, ``and``, ``or`` and notes in parentheses.
    """
    return BETWEEN.fullmatch(unnoted(gap)) is not None


def opens_list(gap: str) -> bool:
    """Say whether an address is the first item of its clause, or of its row.

    Args:
        gap: the text before it.

    Returns:
        Whether no word before it, outside the notes, opens an explanation.
    """
    return CAUSE.search(unnoted(gap).split("(")[0]) is None


def joins_list(gap: str) -> bool:
    """Say whether an address is one more item of the list the last item is in.

    Args:
        gap: the text between the two.

    Returns:
        Whether it joins them, past the rest of a note the last item is in, and
        opens no explanation.
    """
    plain = unnoted(gap).split(")")[-1]
    said = any(opener.search(plain) for opener in (CAUSE, MORE))
    return JOINED.fullmatch(plain) is not None and not said


def items_in(clause: str) -> Sequence[re.Match[str]]:
    """Find the addresses a clause waits for: the items of its list.

    Args:
        clause: the words.

    Returns:
        The match of each: the first address, of the clause or of a row of a
        Markdown list in it, and each one a list joins to the item before it.
        Any other address is in an explanation.
    """
    preface = PREFACE.match(clause)
    start = preface.end() if preface else 0
    found: list[re.Match[str]] = []
    for each in ADDRESS.finditer(clause, start):
        gap = clause[slice(found[-1].end() if found else start, each.start())]
        *before, row = ROW.split(gap)
        wanted = joins_list if found and not before else opens_list
        found.extend([each] if wanted(row) else [])
    return found
