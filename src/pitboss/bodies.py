"""The form of a PR body: the sections it has, or the daily relock's own text."""

import dataclasses
import re
from collections.abc import Sequence, Set

EXECUTION_SECTION = re.compile(r"^## Execution\b", re.M)
# The daily relock (relock-pins.yml) opens its PR on this branch, with this body.
RELOCK_BRANCH = "relock/"
RELOCK_BODY = "The daily relock"


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Sectioned:
    """What a PR body is made of.

    Attributes:
        names: the names of the sections it has.
        relock: whether it is the daily relock's PR: its branch and its body are
            the relock's own.
    """

    names: Set[str]
    relock: bool


def sections_of(body: str, digests: Sequence[str], branch: str) -> Sectioned:
    """Say which sections a body has, and whether it is the relock's.

    Args:
        body: the PR body.
        digests: the digests of its Plan section, none without one.
        branch: the PR's branch.

    Returns:
        The names of the sections it has, and whether it is the relock's.
    """
    found = {"Plan": bool(digests), "Execution": bool(EXECUTION_SECTION.search(body))}
    return Sectioned(
        names={n for n, ok in found.items() if ok},
        relock=branch.startswith(RELOCK_BRANCH) and body.startswith(RELOCK_BODY),
    )
