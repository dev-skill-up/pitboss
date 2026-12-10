"""How ``lint pins`` reads a line: blanks, comments, keys, pins and versions.

The reading is ``bats check-pins``'s, byte for byte (keyword: lint-pins).
"""

import dataclasses
import re

# A blank: space, tab or carriage return.
BLANK = " \t\r"
EXACT = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+(?:[+-][A-Za-z0-9_.+\-]+)?")
PINNED = re.compile(r"[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-/]+@[0-9a-f]{40}")
# A comment starts a span or follows a blank.
COMMENT = re.compile(r"(?:^|(?<=[ \t\r]))#")
KEY = re.compile(r"([A-Za-z0-9_.\-]+):(?=[ \t\r]|$)")
LATEST = re.compile(r"-latest(?![A-Za-z0-9_.\-])")


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Parts:
    """A line taken apart.

    Attributes:
        indent: how many blanks start it.
        content: what is after them and before the comment, blanks at its end off.
        comment: the comment, from its ``#``; empty for none.
    """

    indent: int
    content: str
    comment: str


def split_comment(body: str) -> tuple[str, str]:
    """Cut a span at its comment.

    Args:
        body: the span, its blanks at the start off.

    Returns:
        What is before the comment, its blanks at the end off, and the comment.
    """
    seen = COMMENT.search(body)
    cut = len(body) if seen is None else seen.start()
    return body[:cut].rstrip(BLANK), body[cut:]


def parts_of(text: str) -> Parts:
    """Take a line apart.

    Args:
        text: the line.

    Returns:
        Its parts.
    """
    body = text.lstrip(BLANK)
    content, comment = split_comment(body)
    return Parts(indent=len(text) - len(body), content=content, comment=comment)


def is_item(content: str) -> bool:
    """Say whether a line's content starts a list item: a dash, then a blank or nothing.

    Args:
        content: the content.

    Returns:
        Whether it does (``"" in BLANK`` holds, so a lone dash is one).
    """
    return content.startswith("-") and content[1:2] in BLANK


def after_dash(content: str) -> str:
    """Take a list item's dash off a content.

    Args:
        content: the content.

    Returns:
        What follows the dash and its blanks, or the content when it is no item.
    """
    return content[1:].lstrip(BLANK) if is_item(content) else content


def unquote(value: str) -> str:
    """Take one pair of quotes off a value.

    Args:
        value: the value.

    Returns:
        It, without the quotes around it.
    """
    quoted = len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'"
    return value[1:-1] if quoted else value


def exact(value: str) -> bool:
    """Say whether a version is exact: three numbers, then a ``-`` or ``+`` suffix.

    Args:
        value: the version.

    Returns:
        Whether it is.
    """
    return EXACT.fullmatch(value) is not None


def version_ok(value: str) -> bool:
    """Say whether a version input is exact, or an expression checked at its source.

    Args:
        value: the value, quoted or not.

    Returns:
        Whether it passes.
    """
    plain = unquote(value)
    return plain.startswith("${{") or exact(plain)


def pinned(value: str) -> bool:
    """Say whether a ``uses:`` is ``owner/repository[/path]@`` and 40 hex digits.

    Args:
        value: the value.

    Returns:
        Whether it is.
    """
    return PINNED.fullmatch(value) is not None


def uses_rest(text: str) -> str | None:
    """Find a ``uses:`` line, a step's ``- uses:`` too.

    Args:
        text: the line.

    Returns:
        What follows ``uses:``, none for another line.
    """
    key = after_dash(text.lstrip(BLANK))
    return key[5:] if key.startswith("uses:") else None


def uses_value(rest: str) -> tuple[str, str]:
    """Read the value of a ``uses:``.

    Args:
        rest: what follows ``uses:``.

    Returns:
        The value, one pair of quotes off, and its comment.
    """
    value, comment = split_comment(rest.lstrip(BLANK))
    return unquote(value), comment


def indent_of(text: str) -> int:
    """Count the blanks that start a line.

    Args:
        text: the line.

    Returns:
        How many.
    """
    return len(text) - len(text.lstrip(BLANK))
