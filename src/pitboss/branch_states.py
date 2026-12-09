"""The states of a remote branch: stale, or kept and why (stale-branches)."""

import dataclasses
import enum
from typing import ClassVar

from .kinds import Tag


class Why(enum.Enum):
    """Why a branch is kept, in the words its line says.

    Attributes:
        DEFAULT: the default branch.
        PROTECTED: a branch GitHub protects.
        OPEN_PR: a PR of the branch is open.
        NO_PR: no PR was ever opened from it, so its work may be nobody's yet.
    """

    DEFAULT = "the default branch"
    PROTECTED = "a protected branch"
    OPEN_PR = "a PR of it is open"
    NO_PR = "no PR was opened from it"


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
    """A branch that is not deleted, and why: said, and no work item, so it has no tag.

    Attributes:
        name: the branch.
        why: the first reason that holds.
    """

    name: str
    why: Why


Branch = BranchStale
Judged = BranchStale | BranchKept
