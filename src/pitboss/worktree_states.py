"""The state of a directory of worktrees that nothing keeps (clean-worktrees)."""

import dataclasses
from typing import ClassVar

from .kinds import Tag


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class WorktreeStale:
    """A directory of the one ``clean-worktrees`` scans that nothing keeps.

    Attributes:
        repo: ``owner/name``, as named on the command line.
        path: the directory.
        keep_env_file: the ``--keep-env-file`` of the command line, or empty.
        tag: its tag.
    """

    repo: str
    path: str
    keep_env_file: str = ""
    tag: ClassVar[Tag] = Tag.WORKTREE_STALE


def brief(state: WorktreeStale) -> str:
    """Say what is done with a worktree.

    Args:
        state: the state.

    Returns:
        One line.
    """
    keep = f" --keep-env-file {state.keep_env_file}" if state.keep_env_file else ""
    return (
        f"{state.path}: worktree_stale, no process runs in it, no file names it and "
        "no linked worktree depends on it; "
        f"pitboss act-worktree {state.repo} {state.path}{keep} removes it"
    )
