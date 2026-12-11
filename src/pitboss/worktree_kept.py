"""What keeps a worktree: the judgment ``clean-worktrees`` and ``next`` share.

(keyword: clean-worktrees)
"""

import collections.abc
import dataclasses
import enum
import json
import pathlib
import re
import typing

from . import outcomes, runner


class Kept(enum.Enum):
    """Why a directory is kept.

    Attributes:
        LINK: it is a symbolic link; what it points to is not in the directory.
        NOT_A_WORKTREE: it is a clone, a plain directory or a file.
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
    NO_UPSTREAM = "its branch tracks no remote branch"
    OTHER_REPOSITORY = "its branch tracks another repository"
    OPEN_PULL = "its branch has an open PR"
    NEVER_PUSHED = "its branch was never pushed under its name"
    DIRTY = "its tree is not clean"
    UNPUSHED = "its branch has commits no remote has"
    UNREADABLE = "git could not read it"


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
        return judged_tree(ask)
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
    return judged_tree(ask)


def judged_tree(ask: Ask) -> Kept | None:
    """Find what keeps a worktree by what it holds: changes, or commits no remote has.

    Args:
        ask: runs a git command in the worktree and gives what it printed, stripped.

    Returns:
        The reason, or none when the worktree holds nothing.
    """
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
