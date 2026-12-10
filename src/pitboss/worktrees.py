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

from . import hub, machine, outcomes, pending, runner
from .kinds import Action as Verb
from .worktree_states import WorktreeStale, brief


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


def remove(git: runner.Runner, state: WorktreeStale) -> outcomes.Outcome:
    """Remove a worktree through the repository it belongs to.

    ``git worktree remove`` refuses a tree that is not clean, so a change made since
    it was read is kept; the files git ignores in it go with it.

    Args:
        git: runs ``git``.
        state: the worktree.

    Returns:
        ``Done``; a failed ``git`` raises, and ``outcomes.settled`` says it.
    """
    path = state.path
    common = git(
        ["-C", path, "rev-parse", "--path-format=absolute", "--git-common-dir"]
    ).strip()
    git([f"--git-dir={common}", "worktree", "remove", path])
    return outcomes.Done(do=Verb.REMOVE_WORKTREE)


Act = collections.abc.Callable[[runner.Runner, WorktreeStale], outcomes.Outcome]
ACTIONS: collections.abc.Mapping[Verb, Act] = {Verb.REMOVE_WORKTREE: remove}
PAST = {True: "removed", False: "would remove"}


def dry(args: collections.abc.Sequence[str]) -> str:
    """Stand for ``git`` in a dry run: it is given each call and makes none.

    Args:
        args: the arguments of ``git``; not used.

    Returns:
        An empty answer.
    """
    return ""


def run(git: runner.Runner, state: WorktreeStale) -> outcomes.Outcome:
    """Run the action the machine named for the worktree.

    Args:
        git: runs ``git`` for the action: the real one, or ``dry``.
        state: the worktree.

    Returns:
        What happened.
    """
    return pending.run(
        machine.next_rule(state).do,
        lambda v: outcomes.settled(v, lambda: ACTIONS[v](git, state)),
        lambda: brief(state),
    )


def said(outcome: outcomes.Outcome, past: str) -> str:
    """Say what happened to a worktree.

    Args:
        outcome: what its action gave.
        past: ``removed`` for a run, ``would remove`` for a dry run.

    Returns:
        One line, after the directory.
    """
    if isinstance(outcome, outcomes.Failed):
        return f"failed: {outcome.message}"
    return past


def clean_worktrees_command(
    options: argparse.Namespace, call: hub.Runner, git: hub.Runner
) -> int:
    """List the worktrees of a directory that are finished, or remove them.

    A worktree is finished when its tree is clean and every commit of it is on a
    remote, and either no branch is checked out in it or its branch tracks a branch
    of the repository named, neither its branch nor that branch has an open PR and it
    is not a branch just started from the default branch and never pushed under its
    name. Anything else is kept and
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
    acting = git if options.no_dry_run else dry
    past = PAST[options.no_dry_run]
    return report(git, pathlib.Path(options.directory), pulls, (acting, past))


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


Finish = tuple[runner.Runner, str]


def report(
    git: runner.Runner, directory: pathlib.Path, pulls: Pulls, finish: Finish
) -> int:
    """Deal with each directory of a directory, printing each outcome as it is known.

    Args:
        git: runs ``git``.
        directory: what holds the worktrees.
        pulls: the open PRs.
        finish: the ``git`` the action runs, and the word for it.

    Returns:
        1 when a removal failed, else 0.
    """
    failed = False
    for path in sorted(entry for entry in directory.iterdir() if entry.is_dir()):
        text, bad = dispose(git, path, pulls, finish)
        print(f"{path}: {text}", flush=True)
        failed = failed or bad
    return int(failed)


def dispose(
    git: runner.Runner, path: pathlib.Path, pulls: Pulls, finish: Finish
) -> tuple[str, bool]:
    """Keep a directory that something keeps; run the machine's action on the rest.

    Args:
        git: runs ``git``.
        path: the directory.
        pulls: the open PRs.
        finish: the ``git`` the action runs, and the word for it.

    Returns:
        What was done, and whether it failed.
    """
    kept = why_kept(git, path, pulls)
    if kept:
        return f"kept: {kept.value}", False
    acting, past = finish
    outcome = run(acting, WorktreeStale(path=str(path)))
    return said(outcome, past), isinstance(outcome, outcomes.Failed)
