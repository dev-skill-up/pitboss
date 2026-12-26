"""The keys, the items and the values of a workflow file (keyword: before-tree).

pitboss reads a workflow with no YAML library (pitboss#6: no YAML parser in a tool),
so this reads YAML's block layout by its own rules: a value ends where a line is no
deeper than its key, whatever its text looks like. A value that needs more than that,
an alias or a mapping on one line, is not read, and is said so.
"""

import dataclasses
import re
from collections.abc import Sequence

ITEM = "- "  # the key of a row that is an item of a list
DASH = re.compile(r"-(?:\s+|$)")
KEY = re.compile(
    r"""(?:"(?P<double>[^"]*)"|'(?P<single>[^']*)'"""
    r"""|(?P<plain>[^\s\[\]{}"'|>*&!#%@`,](?:[^:#]|:(?=\S)|(?<=\S)#)*?))\s*:(?:\s+|$)"""
)
PROPERTIES = re.compile(r"\A(?:[&!]\S*(?:\s+|$))+")
BLOCK = re.compile(r"([|>])[-+]?([1-9]?)[-+]?(?:\s+#.*)?")
FOLDED = re.compile(r"^(\S.*)\n(\n*)(?=\S)", re.MULTILINE)
DOUBLE = re.compile(
    r'"((?:[^"\\]|\\.)*)"[ \t]*(?:[ \t]#[^\n]*)?$', re.DOTALL | re.MULTILINE
)
SINGLE = re.compile(r"'((?:[^']|'')*)'(?!')[ \t]*(?:[ \t]#.*)?$", re.MULTILINE)
BREAKS = re.compile(r"[ \t]*\n\s*")
ESCAPE = re.compile(
    r"\\(?:x([0-9a-fA-F]{2})|u([0-9a-fA-F]{4})|(\n[ \t]*)|(.))|[ \t]*\n\s*", re.DOTALL
)
FLOW = ("[", "{")
UNREAD = "*[{%@`"
CONTROLS = {"n": "\n", "t": "\t", "r": "\r", "0": "\0", "e": "\x1b", "N": "\x85"}
NOTHING = re.compile(r"\s*(?:#.*)?")
COMMENT = re.compile(r"(?:^|\s)\s*#.*")


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Row:
    """A key, an item or a value on its own, where it starts.

    Attributes:
        at: its column.
        key: the key, ``ITEM`` for an item, empty for a value on its own.
        value: the text of its value; empty when what it holds is under it, none
            when it is written in a way this does not read.
    """

    at: int
    key: str
    value: str | None = ""


def indent_of(line: str) -> int:
    """Count the spaces a line starts with.

    Args:
        line: the line.

    Returns:
        The count.
    """
    return len(line) - len(line.lstrip(" "))


def quiet(line: str) -> bool:
    """Say whether a line holds nothing: blank, a comment or a document's mark.

    Args:
        line: the line.

    Returns:
        Whether it does.
    """
    return NOTHING.fullmatch(line) is not None or line.startswith(("---", "...", "%"))


def rows_of(text: str) -> Sequence[Row]:
    """Read the rows of a file.

    Args:
        text: the file.

    Returns:
        Its rows, in order.
    """
    lines = text.splitlines()
    found: list[Row] = []
    after = 0
    for at, own in enumerate(lines):
        if at >= after and not quiet(own):
            rows, after = line_of(lines, at, found)
            found.extend(rows)
    return found


def line_of(
    lines: Sequence[str], at: int, before: Sequence[Row]
) -> tuple[Sequence[Row], int]:
    """Read the rows that start on one line.

    Args:
        lines: the file.
        at: the line.
        before: the rows before it.

    Returns:
        Its items, its key and its value, and the line after that value.
    """
    first = lines[at]
    column = indent_of(first)
    top = next((row.at for row in reversed(before) if row.at < column), -1)
    found: list[Row] = []
    while dash := DASH.match(first, column):
        found.append(Row(at=column, key=ITEM))
        top, column = column, dash.end()
    key = KEY.match(first, column)
    start = key.end() if key else column
    value, after = value_at(lines, at, start, column if key else top)
    if key:
        named = key["double"] or key["single"] or key["plain"] or ""
        found.append(Row(at=column, key=named, value=value))
    elif value or value is None:
        found.append(Row(at=column, key="", value=value))
    return found, after


def value_at(
    lines: Sequence[str], at: int, column: int, top: int
) -> tuple[str | None, int]:
    """Read the value that starts at a place of a file.

    Args:
        lines: the file.
        at: the line it starts on.
        column: its column there.
        top: the column of what holds it: a line no deeper is not its own.

    Returns:
        Its text, empty for none on that line and none for one not read, and the
        line after it.
    """
    own = PROPERTIES.sub("", lines[at][column:]).strip()
    after = at + 1
    rest = under(lines[after:], top, "]}" if own[:1] in FLOW else "")
    block = BLOCK.fullmatch(own)
    margin = max(top, 0) + int(block[2]) if block and block[2] else 0
    if NOTHING.fullmatch(own):
        return "", after
    if block:
        text = block_of(rest, margin)
        folded = FOLDED.sub(joined, text) if block[1] == ">" else text
        return folded, after + len(rest)
    if own[0] in "\"'":
        said, last = quoted([own, *lines[after:]])
        return said, after + (len(rest) if said is None else last)
    return None if own[0] in UNREAD else plain([own, *rest]), after + len(rest)


def under(rows: Sequence[str], top: int, closing: str) -> Sequence[str]:
    """Take the lines a value goes on over.

    Args:
        rows: the lines after its first.
        top: the column of what holds it.
        closing: the marks that may close it at that column.

    Returns:
        Those up to the first with text that is no deeper.
    """
    ends = (
        at
        for at, row in enumerate(rows)
        if row.strip() and indent_of(row) <= top and row.strip()[0] not in closing
    )
    return rows[: next(ends, len(rows))]


def block_of(rows: Sequence[str], margin: int) -> str:
    """Read a block of text, ``|`` or ``>``.

    Args:
        rows: its lines.
        margin: the column its text starts at when its mark says it, else 0.

    Returns:
        Its text, as ``|`` has it.
    """
    first = next((indent_of(row) for row in rows if row.strip()), 0)
    start = margin or first
    return "\n".join(row[start:] for row in rows)


def joined(found: re.Match[str]) -> str:
    """Join a line of a block marked ``>`` to the next, neither set deeper.

    Args:
        found: the line, and the blank lines after it.

    Returns:
        The line, then a space, or a break for each blank line.
    """
    return found[1] + (found[2] or " ")


def broken(found: re.Match[str]) -> str:
    """Join two lines of a value that is no block.

    Args:
        found: the break and the space around it.

    Returns:
        A space, or a break for each blank line.
    """
    return "\n" * (found[0].count("\n") - 1) or " "


def escaped(found: re.Match[str]) -> str:
    """Read an escape of a double-quoted value, or a break in one.

    Args:
        found: it.

    Returns:
        Its text.
    """
    code = found[1] or found[2]
    if code:
        return chr(int(code, 16))
    if found[3]:
        return ""
    return CONTROLS.get(found[4], found[4]) if found[4] else broken(found)


def quoted(lines: Sequence[str]) -> tuple[str | None, int]:
    """Read a value in quotes.

    Args:
        lines: its first line, from its quote, and every line after.

    Returns:
        Its text, none when its quote is not closed, and how many lines it goes on
        over.
    """
    text = "\n".join(lines)
    double = text.startswith('"')
    closed = (DOUBLE if double else SINGLE).match(text)
    if closed is None:
        return None, 0
    single = BREAKS.sub(broken, closed[1]).replace("''", "'")
    said = ESCAPE.sub(escaped, closed[1]) if double else single
    return said, closed[0].count("\n")


def plain(lines: Sequence[str]) -> str:
    """Read a value with no quotes.

    Args:
        lines: its lines.

    Returns:
        Its text, up to a comment.
    """
    return BREAKS.sub(broken, COMMENT.split("\n".join(lines))[0].strip())
