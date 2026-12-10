"""The form of a PR body: the sections it has, or the text a workflow opened it with."""

import dataclasses
import enum
import re
from collections.abc import Mapping, Sequence, Set

from . import facet_types as ft

EXECUTION_SECTION = re.compile(r"^## Execution\b", re.M)
# The daily relock (relock-pins.yml) opens its PR on this branch, with this body.
RELOCK_BRANCH = "relock/"
RELOCK_BODY = "The daily relock"


class Opener(enum.Enum):
    """What opened a PR, read from its branch and its body.

    Attributes:
        PERSON: a person or an agent, whose body has its sections.
        RELOCK: the daily relock.
        PUBLISH: the publish workflow of the package repository
            (``.github/workflows/publish.yml`` of bats-lang/repository-prototype),
            whose token is a person's, so its author is no bot (pitboss#663).
    """

    PERSON = enum.auto()
    RELOCK = enum.auto()
    PUBLISH = enum.auto()


# Each workflow that opens a PR: the prefix of its branch and the form of its body.
OPENERS: Mapping[Opener, tuple[str, re.Pattern[str]]] = {
    Opener.RELOCK: (RELOCK_BRANCH, re.compile(re.escape(RELOCK_BODY))),
    Opener.PUBLISH: (
        "publish/",
        re.compile(r"Published by CI from [\w.-]+/[\w.-]+@[0-9a-f]{40}\.\Z"),
    ),
}


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Sectioned:
    """What a PR body is made of.

    Attributes:
        names: the names of the sections it has.
        opener: what opened it: a workflow when its branch and its body are that
            workflow's own.
    """

    names: Set[str]
    opener: Opener


def opener_of(body: str, branch: str) -> Opener:
    """Say what opened a PR.

    Args:
        body: the PR body.
        branch: the PR's branch.

    Returns:
        The workflow whose branch and body it has, else ``PERSON``.
    """
    found = [
        k
        for k, (prefix, form) in OPENERS.items()
        if branch.startswith(prefix) and form.match(body)
    ]
    return next(iter(found), Opener.PERSON)


def sections_of(body: str, digests: Sequence[str], branch: str) -> Sectioned:
    """Say which sections a body has, and what opened the PR.

    Args:
        body: the PR body.
        digests: the digests of its Plan section, none without one.
        branch: the PR's branch.

    Returns:
        The names of the sections it has, and what opened it.
    """
    found = {"Plan": bool(digests), "Execution": bool(EXECUTION_SECTION.search(body))}
    return Sectioned(
        names={n for n, ok in found.items() if ok},
        opener=opener_of(body, branch),
    )


# The body of a PR a workflow opened, which has no sections and is asked for none.
OPENED: Mapping[Opener, ft.Sections] = {
    Opener.RELOCK: ft.Sections.RELOCK,
    Opener.PUBLISH: ft.Sections.PUBLISHED,
}


def sections_kind(sectioned: Sectioned) -> ft.Sections:
    """Read whether a PR's body has its sections, or is a workflow's own.

    Args:
        sectioned: what the body is made of.

    Returns:
        The facet.
    """
    whole = {"Plan", "Execution"} <= sectioned.names
    complete = ft.Sections.COMPLETE if whole else ft.Sections.MISSING
    return OPENED.get(sectioned.opener, complete)
