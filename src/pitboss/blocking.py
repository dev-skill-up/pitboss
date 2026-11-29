"""Stated dependencies: what a PR cannot be worked on until."""

import re
from collections.abc import Sequence

from . import states as s
from .fields import one_of, text_of
from .kinds import Source
from .reading import one

WAITS = re.compile(r"\b(?:cannot|can't|can not) be worked on until\b(.*)$", re.I | re.M)
ADDRESS = re.compile(r"(?:([\w.-]+/[\w.-]+))?#(\d+)")
STATES = {"open", "closed"}


def stated(text: str, repo: str) -> Sequence[s.Ref]:
    """Read the items a text says it cannot be worked on until.

    Args:
        text: a body or a comment.
        repo: ``owner/name`` for a bare ``#N``.

    Returns:
        Each item once, in the order of its address.
    """
    found = {
        (slug or repo, int(n))
        for line in WAITS.findall(text)
        for slug, n in ADDRESS.findall(line)
    }
    return [s.Ref(repo=r, number=n) for r, n in sorted(found)]  # noqa: SLD801


def still_open(items: Sequence[tuple[s.Ref, str]]) -> Sequence[s.Ref]:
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
