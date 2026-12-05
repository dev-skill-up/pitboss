"""The command ``clean-worktrees`` (keyword: clean-worktrees).

It stands alone: it reads the pull requests of one repository and the worktrees of one
directory, and shares no state with the rest of pitboss.
"""

import argparse
import collections.abc
import dataclasses
import enum
import json
import pathlib

from . import hub, outcomes, runner


class Kept(enum.Enum):
    """Why a directory is kept.

    Attributes:
        NOT_A_WORKTREE: it is a clone, a plain directory or a file.
        DEVICE: it is under /dev.
        DETACHED: no branch is checked out in it.
        OPEN_PULL: its branch has an open PR.
        DIRTY: its tree is not clean.
        UNPUSHED: a local commit is on no remote.
        UNREADABLE: git could not read it.
    """

    NOT_A_WORKTREE = "not a linked worktree"
    DEVICE = "under /dev"
    DETACHED = "no branch is checked out"
    OPEN_PULL = "its branch has an open PR"
    DIRTY = "its tree is not clean"
    UNPUSHED = "it has commits no remote has"
    UNREADABLE = "git could not read it"


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Said:
    """What is done with one directory.

    Attributes:
        text: what is printed after the directory.
        failed: whether a removal failed.
    """

    text: str
    failed: bool


def open_branches(text: str, repo: str) -> collections.abc.Set[str]:
    """Read the branches of ``repo`` that an open PR comes from.

    Args:
        text: the answer of ``pulls?state=open``, every page.
        repo: ``owner/name``; a PR from a fork of the same name is not counted.

    Returns:
        The branch names.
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


def ask(git: runner.Runner, path: pathlib.Path, *args: str) -> str | None:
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


def why_kept(
    git: runner.Runner, path: pathlib.Path, open_now: collections.abc.Set[str]
) -> Kept | None:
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


def remove(git: runner.Runner, path: pathlib.Path) -> Said:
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
        return Said(text=f"failed: {failure.message}", failed=True)
    return Said(text="removed", failed=False)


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
            runner.get(call, f"repos/{options.repo}/pulls?state=open"), options.repo
        )
    except (ValueError, KeyError, TypeError) as bad:
        print(f"{options.repo}: cannot read the open PRs ({bad!r})")
        return 1
    finish = remove if options.no_dry_run else would_remove
    return report(git, pathlib.Path(options.directory), open_now, finish)


Finish = collections.abc.Callable[[runner.Runner, pathlib.Path], Said]


def report(
    git: runner.Runner,
    directory: pathlib.Path,
    open_now: collections.abc.Set[str],
    finish: Finish,
) -> int:
    """Deal with each directory of a directory and print what was done.

    Args:
        git: runs ``git``.
        directory: what holds the worktrees.
        open_now: the branches with an open PR.
        finish: what is done with a finished worktree.

    Returns:
        1 when a removal failed, else 0.
    """
    done = [
        (path, dispose(git, path, open_now, finish))
        for path in sorted(directory.iterdir())
        if path.is_dir()
    ]
    print("\n".join(f"{path}: {what.text}" for path, what in done))
    return int(any(what.failed for _, what in done))


def would_remove(git: runner.Runner, path: pathlib.Path) -> Said:
    """Say that a finished worktree would go, and leave it.

    Args:
        git: runs ``git``; not used.
        path: the worktree; not used.

    Returns:
        The line for a dry run.
    """
    return Said(text="would remove", failed=False)


def dispose(
    git: runner.Runner,
    path: pathlib.Path,
    open_now: collections.abc.Set[str],
    finish: Finish,
) -> Said:
    """Keep a directory that something keeps, and finish the others.

    Args:
        git: runs ``git``.
        path: the directory.
        open_now: the branches with an open PR.
        finish: what is done with a finished worktree: remove it, or say so.

    Returns:
        What was done.
    """
    kept = why_kept(git, path, open_now)
    if kept:
        return Said(text=f"kept: {kept.value}", failed=False)
    return finish(git, path)
