"""The prose of a text: what is not code, a table row or a quote.

What a text quotes is no statement of its own (pitboss#597, pitboss#648): a
fenced code block, a code span, and a line that is a table row or a quote. The
readers of a body blank it in place, so every other character keeps its
position and what they read can be taken from the text as it is.
"""

import re
from collections.abc import Sequence

OPEN_FENCE = r"^ {0,3}(`{3,}|~{3,})[^\n]*\n"
FENCE = re.compile(OPEN_FENCE + r".*?(?:^ {0,3}\1[^\n]*$|\Z)", re.M | re.S)
SPAN = re.compile(r"``[^\n]*?``|`[^`\n]*`")
ROW = re.compile(r"^ {0,3}[|>][^\n]*$", re.M)
CODE = (FENCE, SPAN)


def blanked(text: str, hidden: Sequence[re.Pattern[str]]) -> str:
    """Blank what patterns find in a text, keeping every other character in place.

    Args:
        text: the text.
        hidden: what to blank.

    Returns:
        The text, each character found a space, each line break kept.
    """
    for each in hidden:
        text = each.sub(lambda found: re.sub(r"[^\n]", " ", found[0]), text)
    return text


def unquoted(text: str) -> str:
    """Blank the code blocks, table rows and quotes of a text, not its code spans.

    Args:
        text: the text.

    Returns:
        The text, every other character in place.
    """
    return blanked(text, [FENCE, ROW])
