"""Digests of texts: of a body, of its Plan section."""

import hashlib
import re
from collections.abc import Sequence

from . import prose

PLAN_SECTION = re.compile(r"^## Plan\n.*?(?=^## |\Z)", re.M | re.S)


EXPANDED = re.compile(
    r"^(?P<fence>`{3,})pitboss-expand sha256=(?P<digest>[0-9a-f]{16})"
    r"(?: head=[0-9a-f]{40})?[ \t]*\n(?P<inside>(?:.*\n)*?)(?P=fence)[ \t]*$",
    re.M,
)


RUN_ADDRESS = re.compile(
    r"(https://github\.com/[\w.-]+/[\w.-]+)/actions/runs/\d+(?:/job/\d+)?"
)


def text_digest(text: str) -> str:
    """Digest a text: line endings as ``\\n``, no trailing white space.

    Args:
        text: the text.

    Returns:
        The first 16 hex digits of its SHA-256.
    """
    plain = re.sub(r"\r\n?", "\n", text).rstrip()
    return hashlib.sha256(plain.encode()).hexdigest()[:16]


def collapse(block: re.Match[str]) -> str:
    """Say a block ``expand`` produced as its command line.

    Args:
        block: a fenced block that names a digest.

    Returns:
        The ``$ command`` line when the block's contents have that digest, else
        the block as it is.
    """
    inside = block.group("inside")
    if inside.startswith("$ ") and text_digest(inside) == block.group("digest"):
        return inside.split("\n", 1)[0]
    return block.group(0)


def plan_digests(body: str) -> Sequence[str]:
    """Digest the Plan section of a PR body, the heading included.

    It ends at the next heading; a line of a fenced block is none (``prose``).

    Args:
        body: the PR body.

    Returns:
        The digests a review may record: each expanded block as its command and the
        run and job ids of Actions addresses dropped, then the same with the ids
        kept. Empty when the body has no Plan section.
    """
    found = PLAN_SECTION.search(prose.blanked(body, [prose.FENCE]))
    if found is None:
        return []
    collapsed = EXPANDED.sub(collapse, body[slice(*found.span())])
    return [
        text_digest(RUN_ADDRESS.sub(r"\1/actions/runs", collapsed)),
        text_digest(collapsed),
    ]
