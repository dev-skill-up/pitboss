"""The state of a linked worktree that holds nothing (clean-worktrees)."""

import dataclasses
from typing import ClassVar

from .kinds import Tag


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class WorktreeStale:
    """A linked worktree whose tree is clean and whose every commit is on a remote.

    Attributes:
        path: the worktree's directory.
        tag: its tag.
    """

    path: str
    tag: ClassVar[Tag] = Tag.WORKTREE_STALE


def brief(state: WorktreeStale) -> str:
    """Say what is done with a worktree.

    Args:
        state: the state.

    Returns:
        One line.
    """
    return f"{state.path}: worktree_stale, it holds nothing"
