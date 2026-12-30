"""The files a ticket lists in a sentence as its steps (pitboss#776).

A ticket may list its steps in prose, with no heading and no numbers: "made by
JavaScript of ours: `a.js` (677 lines), `b.js` and the 28 `*-books.js`" (quire#1342).
Such a list is the ticket's steps only when its own Done-when names two or more of
the files, so a sentence that cites files is no plan. A list of anything but files,
such as the functions that call another, is none either: a migration is not split by
its callers (pitboss#569).

The list has no numbers, so the number a piece gives is its writer's own order, and
the step it is, is the listed file it names.
"""

import re
from collections.abc import Mapping

from . import clause_items, prose
from .ticket_states import Stage
from .ticketed import TicketForm

FILE = re.compile(r"`[\w./*-]+\.\w+`")
# What joins a file to the one before it: "," or "and", then "the" or "the 28".
JOINT = r"\s*(?:,\s*and\b|,|\band\b)\s*(?:the\s+)?(?:\d+\s+)?"
LINK = re.compile(rf"{JOINT}$")
LIST = re.compile(rf":\s*{FILE.pattern}(?:{JOINT}{FILE.pattern})+")
DONE_WHEN = re.compile(r"^## Done when\s*$", re.M)


def names(text: str, file: str) -> bool:
    """Say whether a text names a file, by its path or by its last part.

    Args:
        text: the text.
        file: the path.

    Returns:
        Whether it does, as a whole name.
    """
    last = re.escape(file.rpartition("/")[2])
    return re.search(rf"(?<![\w*-]){last}(?!\w)", text) is not None


def unnoted(text: str) -> str:
    """Blank what a text quotes and its notes, keeping every other character in place.

    Args:
        text: the text.

    Returns:
        The text with no code block, table row, quote or note in parentheses.
    """
    plain = prose.unquoted(text)
    while clause_items.NOTE.search(plain):
        plain = prose.blanked(plain, [clause_items.NOTE])
    return plain


def steps_in(text: str, plain: str, found: re.Match[str]) -> Mapping[str, Stage]:
    """Number the files of one list.

    Args:
        text: the text.
        plain: the text with its notes blanked.
        found: the match of the list, in ``plain``.

    Returns:
        The step of each file, in the order of the list, in the text's own words:
        the file and any note that follows it.
    """
    files = list(FILE.finditer(plain, found.start(), found.end()))
    ends = [*(x.start() for x in files[1:]), found.end()]
    return {
        x[0].strip("`"): Stage(
            number=n, text=LINK.sub("", text[slice(x.start(), end)]).strip()
        )
        for n, (x, end) in enumerate(zip(files, ends), start=1)
    }


def listed(body: str) -> Mapping[str, Stage]:
    """Read the files a ticket lists as its steps.

    Args:
        body: its body.

    Returns:
        The step of each file of the first list of which its Done-when names two or
        more files; none when it has no such list.
    """
    text, *after = DONE_WHEN.split(body)
    rows = "\n".join(after)
    plain = unnoted(text)
    lists = [steps_in(text, plain, each) for each in LIST.finditer(plain)]
    return next((x for x in lists if sum(names(rows, f) for f in x) > 1), {})


def step_named(form: TicketForm, steps: Mapping[str, Stage]) -> int | None:
    """Read which listed file a piece is about.

    Args:
        form: what the piece says of itself.
        steps: the step of each file its parent lists.

    Returns:
        The number of the one step that the first of its Done-when, its title and
        its text to name any names; none when that names two, or all name none.
    """
    rows = "\n".join(f"{x.claim}\n{x.evidence}" for x in form.done_when)
    said = [
        [step.number for file, step in steps.items() if names(text, file)]
        for text in (rows, form.title, form.body)
    ]
    found = next((x for x in said if x), [])
    return found[0] if len(found) == 1 else None
