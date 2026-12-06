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
        LINK: it is a symbolic link; what it points to is not in the directory.
        NOT_A_WORKTREE: it is a clone, a plain directory or a file.
        DETACHED: no branch is checked out in it.
        NO_UPSTREAM: its branch tracks no remote branch.
        OTHER_REPOSITORY: the remote its branch tracks is not OWNER/NAME on github.com.
        OPEN_PULL: its branch, or the remote branch it tracks, has an open PR.
        NEVER_PUSHED: its branch tracks the default branch and no remote branch has
            its name: work just started.
        DIRTY: its tree is not clean.
        UNPUSHED: a commit of its branch is on no remote.
        UNREADABLE: git could not read it.
    """

    LINK = "a symbolic link"
    NOT_A_WORKTREE = "not a linked worktree"
    DETACHED = "no branch is checked out"
    NO_UPSTREAM = "its branch tracks no remote branch"
    OTHER_REPOSITORY = "its branch tracks another repository"
    OPEN_PULL = "its branch has an open PR"
    NEVER_PUSHED = "its branch was never pushed under its name"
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
        default: the default branch of ``repo``.
    """

    repo: str
    branches: collections.abc.Set[str]
    default: str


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


# A GitHub remote's address, in the three forms git takes, and its owner/name.
GITHUB = re.compile(
    r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
    r"(?P<repo>[^/]+/[^/]+?)(?:\.git)?"
)


def on_github(url: str, repo: str) -> bool:
    """Say whether a remote's address is the GitHub repository named.

    Args:
        url: the address, as ``https://github.com/owner/name``,
            ``git@github.com:owner/name`` or ``ssh://git@github.com/owner/name``,
            each with or without ``.git``.
        repo: ``owner/name``; GitHub compares it without regard to case.

    Returns:
        Whether it is that repository on github.com.
    """
    found = GITHUB.fullmatch(url)
    return found is not None and found.group("repo").lower() == repo.lower()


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
    if not on_github(ask("config", "--get", f"remote.{remote}.url"), pulls.repo):
        return Kept.OTHER_REPOSITORY
    return judged_branch(ask, pulls, Tracking(remote=remote, branch=branch, ref=ref))


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Tracking:
    """A local branch and the remote branch it tracks.

    Attributes:
        remote: the remote's name.
        branch: the local branch.
        ref: the remote branch it tracks, as ``refs/heads/<name>``.
    """

    remote: str
    branch: str
    ref: str


def judged_branch(ask: Ask, pulls: Pulls, tracking: Tracking) -> Kept | None:
    """Find what keeps a worktree whose branch tracks a branch of the repository.

    Args:
        ask: runs a git command in the worktree and gives what it printed, stripped.
        pulls: the open PRs.
        tracking: its branch and what it tracks.

    Returns:
        The reason, or none when the worktree may go.
    """
    upstream = tracking.ref.removeprefix("refs/heads/")
    named = f"refs/remotes/{tracking.remote}/{tracking.branch}"
    if {tracking.branch, upstream} & pulls.branches:
        return Kept.OPEN_PULL
    if upstream == pulls.default and not ask("for-each-ref", named):
        return Kept.NEVER_PUSHED
    if ask("status", "--porcelain", "--untracked-files=normal"):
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
    if path.is_symlink():
        return Kept.LINK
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
    neither its branch nor that branch has an open PR, it is not a branch just
    started from the default branch and never pushed under its name, its tree is
    clean and every commit of its branch is on a remote. Anything else is kept and
    said so.

    Args:
        options: the command line; ``repo`` names the PRs, ``directory`` holds the
            worktrees, and they are removed only with ``--no-dry-run``.
        call: runs ``gh``.
        git: runs ``git``.

    Returns:
        1 when the PRs cannot be read or a removal failed, else 0.
    """
    try:
        pulls = read_pulls(call, options.repo)
    except (ValueError, KeyError, TypeError) as bad:
        print(
            f"{options.repo}: cannot read the open PRs or the default branch ({bad!r})"
        )
        return 1
    finish = remove if options.no_dry_run else would_remove
    return report(git, pathlib.Path(options.directory), pulls, finish)


def read_pulls(call: hub.Runner, repo: str) -> Pulls:
    """Read the open PRs and the default branch of a repository.

    Args:
        call: runs ``gh``.
        repo: ``owner/name``.

    Returns:
        What the command judges by.
    """
    pulls = runner.get(call, f"repos/{repo}/pulls?state=open")
    about = json.loads(runner.get(call, f"repos/{repo}"))
    return Pulls(
        repo=repo,
        branches=open_branches(pulls, repo),
        default=about[0]["default_branch"],
    )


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
    for path in sorted(entry for entry in directory.iterdir() if entry.is_dir()):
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
