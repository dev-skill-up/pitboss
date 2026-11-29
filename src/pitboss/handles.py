"""What names a PR, and what a review records of it."""

import dataclasses
from collections.abc import Sequence


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Ref:
    """A ticket named in full.

    Attributes:
        repo: ``owner/name``.
        number: the ticket.
    """

    repo: str
    number: int


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Handle:
    """What names a PR and what it says it fixes.

    Attributes:
        number: its number.
        head: its head sha.
        branch: its branch.
        fixes: the tickets its body fixes.
    """

    number: int
    head: str
    branch: str
    fixes: Sequence[Ref]
