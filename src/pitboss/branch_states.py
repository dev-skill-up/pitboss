"""The states of a remote branch: stale, or kept and why (stale-branches)."""

import dataclasses
import enum
from typing import ClassVar

from .kinds import Tag


class Why(enum.Enum):
    """Why a branch is kept.

    Attributes:
        PROTECTED: the default branch, or one GitHub protects.
        OPEN_PR: a PR of the branch is open.
        NO_PR: no PR was ever opened from it, so its work may be nobody's yet.
    """

    PROTECTED = enum.auto()
    OPEN_PR = enum.auto()
    NO_PR = enum.auto()


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class BranchStale:
    """A branch whose every PR is merged or closed.

    Attributes:
        name: the branch.
        pull: its newest PR.
        note: why it is deleted.
        tag: its tag.
    """

    name: str
    pull: int
    note: str
    tag: ClassVar[Tag] = Tag.BRANCH_STALE


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class BranchKept:
    """A branch that is not deleted, and why.

    Attributes:
        name: the branch.
        why: the reason.
        note: the reason in words.
        tag: its tag.
    """

    name: str
    why: Why
    note: str
    tag: ClassVar[Tag] = Tag.BRANCH_KEPT


Branch = BranchStale | BranchKept
