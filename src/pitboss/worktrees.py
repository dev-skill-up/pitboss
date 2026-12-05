"""The command ``clean-worktrees`` (keyword: clean-worktrees).

It stands alone: it reads the pull requests of one repository and the worktrees of one
directory, and shares no state with the rest of pitboss.
"""

import argparse
import dataclasses
import enum
import json
import pathlib
from collections.abc import Set

from . import hub, outcomes
from .runner import Runner, get


class Kept(enum.Enum):
    """Why a directory is kept."""

    NOT_A_WORKTREE = "not a linked worktree"
    DEVICE = "under /dev"
    DETACHED = "no branch is checked out"
    OPEN_PULL = "its branch has an open PR"
    DIRTY = "its tree is not clean"
    UNPUSHED = "it has commits no remote has"
    UNREADABLE = "git could not read it"


@dataclasses.dataclass(frozen=True, slots=True)
class Said:
    """What is done with one directory.

    Attributes:
        text: what is printed after the directory.
        failed: whether a removal failed.
    """

    text: str
    failed: bool


def open_branches(text: str, repo: str) -> Set[str]:
    """Read the branches of ``repo`` that an open PR comes from.

    Args:
        text: the answer of ``pulls?state=open``, every page.
        repo: ``owner/name``; a PR from a fork of the same name is not counted.

    Returns:
        The branch names.

    Raises:
        ValueError: when the text is not a list of pages of PRs.
    """
    pages = json.loads(text)
    rows = [row for page in pages for row in page]
    heads = [row["head"] for row in rows]
    return frozenset(
        head["ref"] for head in heads if (head["repo"] or {}).get("full_name") == repo
    )


def in_dev(path: pathlib.Path) -> bool:
    """Say whether a path is under ``/dev``.

    Args:
        path: the directory.

    Returns:
        Whether its real path is ``/dev`` or inside it.
    """
    here = path.resolve()
    return here == pathlib.Path("/dev") or pathlib.Path("/dev") in here.parents


def ask(git: Runner, path: pathlib.Path, *args: str) -> str | None:
    """Ask git about a directory.

    Args:
        git: runs ``git``.
        path: the directory.
        *args: the git command and its arguments.

    Returns:
        What git printed, stripped, or none when git failed.
    """
    try:
        return git(["-C", str(path), *args]).strip()
    except outcomes.Failure:
        return None


def why_kept(git: Runner, path: pathlib.Path, open_now: Set[str]) -> Kept | None:
    """Find what keeps a directory, in the order that costs least.

    Args:
        git: runs ``git``.
        path: the directory.
        open_now: the branches with an open PR.

    Returns:
        The reason, or none when the directory may go.
    """
    if in_dev(path):
        return Kept.DEVICE
    if not (path / ".git").is_file():
        return Kept.NOT_A_WORKTREE
    branch = ask(git, path, "symbolic-ref", "--short", "-q", "HEAD")
    if branch is None:
        return Kept.DETACHED
    dirty = ask(git, path, "status", "--porcelain")
    unpushed = ask(git, path, "rev-list", "--branches", "--not", "--remotes")
    if dirty is None or unpushed is None:
        return Kept.UNREADABLE
    return (
        Kept.OPEN_PULL
        if branch in open_now
        else Kept.DIRTY if dirty else Kept.UNPUSHED if unpushed else None
    )


def remove(git: Runner, path: pathlib.Path) -> Said:
    """Remove a worktree through the repository it belongs to.

    ``git worktree remove`` refuses a tree that is not clean, so a change made since
    it was read is kept.

    Args:
        git: runs ``git``.
        path: the worktree.

    Returns:
        What happened to it.
    """
    try:
        common = git(
            ["-C", str(path), "rev-parse", "--path-format=absolute", "--git-common-dir"]
        ).strip()
        git([f"--git-dir={common}", "worktree", "remove", str(path)])
    except outcomes.Failure as failure:
        return Said(f"failed: {failure.message}", failed=True)
    return Said("removed", failed=False)


def clean_worktrees_command(
    options: argparse.Namespace, call: hub.Runner, git: hub.Runner
) -> int:
    """List the worktrees of a directory that are finished, or remove them.

    A worktree is finished when its branch has no open PR, its tree is clean and every
    commit of every local branch is on a remote. Anything else is kept and said so.

    Args:
        options: the command line; ``repo`` names the PRs, ``directory`` holds the
            worktrees, and they are removed only with ``--no-dry-run``.
        call: runs ``gh``.
        git: runs ``git``.

    Returns:
        1 when the PRs cannot be read or a removal failed, else 0.
    """
    try:
        open_now = open_branches(
            get(call, f"repos/{options.repo}/pulls?state=open"), options.repo
        )
    except (ValueError, KeyError, TypeError) as bad:
        print(f"{options.repo}: cannot read the open PRs ({bad!r})")
        return 1
    done = [
        (path, said(git, path, open_now, options.no_dry_run))
        for path in sorted(pathlib.Path(options.directory).iterdir())
        if path.is_dir()
    ]
    print("\n".join(f"{path}: {what.text}" for path, what in done))
    return int(any(what.failed for _, what in done))


def said(git: Runner, path: pathlib.Path, open_now: Set[str], delete: bool) -> Said:
    """Say what is done with one directory, and do it when asked.

    Args:
        git: runs ``git``.
        path: the directory.
        open_now: the branches with an open PR.
        delete: whether a finished worktree is removed, else only listed.

    Returns:
        What was done.
    """
    kept = why_kept(git, path, open_now)
    if kept:
        return Said(f"kept: {kept.value}", failed=False)
    return remove(git, path) if delete else Said("would remove", failed=False)
