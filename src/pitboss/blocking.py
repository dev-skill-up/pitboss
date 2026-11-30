"""Stated dependencies: what a PR cannot be worked on until."""

import re
from collections.abc import Sequence

from . import handles
from .fields import one_of, text_of
from .kinds import Source
from .reading import one, refs_at

WAITS = re.compile(r"\b(?:cannot|can't|can not) be worked on until\b(.*)$", re.I | re.M)
ADDRESS = re.compile(r"(?:([\w.-]+/[\w.-]+))?#(\d+)")
STATES = {"open", "closed"}


def stated(text: str, repo: str) -> Sequence[handles.Ref]:
    """Read the items a text says it cannot be worked on until.

    Args:
        text: a body or a comment.
        repo: ``owner/name`` for a bare ``#N``.

    Returns:
        Each item once, in the order of its address.
    """
    return refs_at(
        (a for line in WAITS.findall(text) for a in ADDRESS.findall(line)), repo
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
