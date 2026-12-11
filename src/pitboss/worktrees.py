"""The command ``clean-worktrees`` (keyword: clean-worktrees).

It stands alone: it reads the pull requests of one repository and the worktrees of one
directory, and shares no state with the rest of pitboss.
"""

import argparse
import collections.abc
import json
import pathlib

from . import hub, machine, outcomes, pending, runner
from .kinds import Action as Verb
from .worktree_kept import Pulls, open_branches, why_kept
from .worktree_states import WorktreeStale, brief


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
    acting = git if options.no_dry_run else dry
    finish = (acting, PAST[options.no_dry_run])
    directory = pathlib.Path(options.directory)
    return judging(options, call, lambda pulls: report(git, directory, pulls, finish))


def judging(
    options: argparse.Namespace,
    call: hub.Runner,
    then: collections.abc.Callable[[Pulls], int],
) -> int:
    """Read the open PRs and the default branch, and go on, or say they cannot be read.

    Args:
        options: the command line; ``repo`` names the repository.
        call: runs ``gh``.
        then: what is done with what was read.

    Returns:
        What ``then`` gave, or 1 when ``gh`` answered something else.
    """
    try:
        pulls = read_pulls(call, options.repo)
    except (ValueError, KeyError, TypeError) as bad:
        print(
            f"{options.repo}: cannot read the open PRs or the default branch ({bad!r})"
        )
        return 1
    return then(pulls)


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
    for path in entries(directory):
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
    outcome = run(acting, WorktreeStale(repo=pulls.repo, path=str(path)))
    return said(outcome, past), isinstance(outcome, outcomes.Failed)


def entries(directory: pathlib.Path) -> collections.abc.Sequence[pathlib.Path]:
    """List the directories of a directory, by name.

    Args:
        directory: what holds the worktrees.

    Returns:
        Each directory in it.
    """
    return sorted(entry for entry in directory.iterdir() if entry.is_dir())


def stale_in(
    git: runner.Runner, directory: pathlib.Path, pulls: Pulls
) -> collections.abc.Sequence[WorktreeStale]:
    """Find the worktrees of a directory that hold nothing: the sweep's lines.

    Args:
        git: runs ``git``.
        directory: what holds the worktrees.
        pulls: the open PRs.

    Returns:
        The state of each, in the order of the names.
    """
    return [
        WorktreeStale(repo=pulls.repo, path=str(path))
        for path in entries(directory)
        if why_kept(git, path, pulls) is None
    ]


def stale_across(
    options: argparse.Namespace, call: hub.Runner, git: hub.Runner
) -> collections.abc.Sequence[WorktreeStale]:
    """Find the worktrees of ``--worktrees`` that hold nothing, each once.

    Args:
        options: the command line.
        call: runs ``gh``.
        git: runs ``git``.

    Returns:
        Each finished worktree, under the first repository that judged it.
    """
    if not options.worktrees:
        return []
    first: dict[str, WorktreeStale] = {}
    for repo in options.repo:
        found = stale_in(git, pathlib.Path(options.worktrees), read_pulls(call, repo))
        for state in found:
            first.setdefault(state.path, state)
    return list(first.values())


def act_worktree_command(
    options: argparse.Namespace, call: hub.Runner, git: hub.Runner
) -> int:
    """Run the machine's action on one worktree, if it still holds nothing.

    Args:
        options: the command line; ``repo`` names the PRs, ``path`` the worktree.
        call: runs ``gh``.
        git: runs ``git``.

    Returns:
        1 when the worktree is kept or the removal failed, else 0.
    """
    return judging(options, call, lambda pulls: acted(options, git, pulls))


def acted(options: argparse.Namespace, git: hub.Runner, pulls: Pulls) -> int:
    """Remove one worktree through the machine, unless something keeps it.

    Args:
        options: the command line; ``path`` is the worktree.
        git: runs ``git``.
        pulls: the open PRs.

    Returns:
        1 when the worktree is kept or the removal failed, else 0.
    """
    kept = why_kept(git, pathlib.Path(options.path), pulls)
    outcome = (
        None if kept else run(git, WorktreeStale(repo=pulls.repo, path=options.path))
    )
    print(f"{options.path}: kept: {kept.value}" if kept else outcome)
    return int(kept is not None or isinstance(outcome, outcomes.Failed))
