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
import re
import typing

from . import hub, outcomes, runner


class Kept(enum.Enum):
    """Why a directory is kept.

    Attributes:
        NOT_A_WORKTREE: it is a clone, a plain directory or a file.
        DETACHED: no branch is checked out in it.
        NO_UPSTREAM: its branch tracks no remote branch.
        OTHER_REPOSITORY: the remote its branch tracks is not the repository named.
        OPEN_PULL: the remote branch its branch tracks has an open PR.
        DIRTY: its tree is not clean.
        UNPUSHED: a commit of its branch is on no remote.
        UNREADABLE: git could not read it.
    """

    NOT_A_WORKTREE = "not a linked worktree"
    DETACHED = "no branch is checked out"
    NO_UPSTREAM = "its branch tracks no remote branch"
    OTHER_REPOSITORY = "its branch tracks another repository"
    OPEN_PULL = "its branch has an open PR"
    DIRTY = "its tree is not clean"
    UNPUSHED = "its branch has commits no remote has"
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


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Pulls:
    """The open PRs of the repository named.

    Attributes:
        repo: ``owner/name``.
        branches: the branches of ``repo`` an open PR comes from.
    """

    repo: str
    branches: collections.abc.Set[str]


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


def repository_of(url: str) -> str:
    """Read the ``owner/name`` a remote's address ends with.

    Args:
        url: the address, as ``https://host/owner/name.git`` or
            ``git@host:owner/name.git``.

    Returns:
        Its last two parts.
    """
    parts = re.split("[/:]", url.removesuffix(".git"))
    return "/".join(parts[-2:])


class Ask(typing.Protocol):
    """Runs a git command in one worktree."""

    def __call__(self, *args: str) -> str:
        """Run it.

        Args:
            *args: the git command and its arguments.

        Returns:
            What git printed, stripped.
        """


# The remote a branch tracks and the branch it tracks there, by ``for-each-ref``.
TRACKED = "--format=%(upstream:remotename) %(upstream:remoteref)"


def judged(ask: Ask, pulls: Pulls) -> Kept | None:
    """Find what keeps a worktree, in the order that costs least.

    Args:
        ask: runs a git command in the worktree and gives what it printed, stripped.
        pulls: the open PRs.

    Returns:
        The reason, or none when the worktree may go.
    """
    branch = ask("branch", "--show-current")
    if not branch:
        return Kept.DETACHED
    tracked = ask("for-each-ref", TRACKED, f"refs/heads/{branch}")
    remote, _, ref = tracked.partition(" ")
    if not remote:
        return Kept.NO_UPSTREAM
    if repository_of(ask("remote", "get-url", remote)) != pulls.repo:
        return Kept.OTHER_REPOSITORY
    if ref.removeprefix("refs/heads/") in pulls.branches:
        return Kept.OPEN_PULL
    if ask("status", "--porcelain"):
        return Kept.DIRTY
    if ask("rev-list", "HEAD", "--not", "--remotes"):
        return Kept.UNPUSHED
    return None


def why_kept(git: runner.Runner, path: pathlib.Path, pulls: Pulls) -> Kept | None:
    """Find what keeps a directory.

    Args:
        git: runs ``git``.
        path: the directory.
        pulls: the open PRs.

    Returns:
        The reason, or none when the directory may go.
    """
    if not (path / ".git").is_file():
        return Kept.NOT_A_WORKTREE
    try:
        return judged(lambda *args: git(["-C", str(path), *args]).strip(), pulls)
    except outcomes.Failure:
        return Kept.UNREADABLE


def remove(git: runner.Runner, path: pathlib.Path) -> Said:
    """Remove a worktree through the repository it belongs to.

    ``git worktree remove`` refuses a tree that is not clean, so a change made since
    it was read is kept; the files git ignores in it go with it.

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

    A worktree is finished when its branch tracks a branch of the repository named,
    that branch has no open PR, its tree is clean and every commit of its branch is
    on a remote. Anything else is kept and said so.

    Args:
        options: the command line; ``repo`` names the PRs, ``directory`` holds the
            worktrees, and they are removed only with ``--no-dry-run``.
        call: runs ``gh``.
        git: runs ``git``.

    Returns:
        1 when the PRs cannot be read or a removal failed, else 0.
    """
    try:
        branches = open_branches(
            runner.get(call, f"repos/{options.repo}/pulls?state=open"), options.repo
        )
    except (ValueError, KeyError, TypeError) as bad:
        print(f"{options.repo}: cannot read the open PRs ({bad!r})")
        return 1
    finish = remove if options.no_dry_run else would_remove
    pulls = Pulls(repo=options.repo, branches=branches)
    return report(git, pathlib.Path(options.directory), pulls, finish)


Finish = collections.abc.Callable[[runner.Runner, pathlib.Path], Said]


def report(
    git: runner.Runner, directory: pathlib.Path, pulls: Pulls, finish: Finish
) -> int:
    """Deal with each directory of a directory, printing each outcome as it is known.

    Args:
        git: runs ``git``.
        directory: what holds the worktrees.
        pulls: the open PRs.
        finish: what is done with a finished worktree.

    Returns:
        1 when a removal failed, else 0.
    """
    failed = False
    for path in sorted(p for p in directory.iterdir() if p.is_dir()):
        what = dispose(git, path, pulls, finish)
        print(f"{path}: {what.text}", flush=True)
        failed = failed or what.failed
    return int(failed)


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
    git: runner.Runner, path: pathlib.Path, pulls: Pulls, finish: Finish
) -> Said:
    """Keep a directory that something keeps, and finish the others.

    Args:
        git: runs ``git``.
        path: the directory.
        pulls: the open PRs.
        finish: what is done with a finished worktree: remove it, or say so.

    Returns:
        What was done.
    """
    kept = why_kept(git, path, pulls)
    if kept:
        return Said(text=f"kept: {kept.value}", failed=False)
    return finish(git, path)
