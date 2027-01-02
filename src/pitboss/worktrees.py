"""The command ``clean-worktrees`` (keyword: clean-worktrees).

It stands alone: it reads one directory and the processes and the environment file
that keep a directory in it, and shares no state with the rest of pitboss. It reads
no PR and judges no branch (pitboss#695).
"""

import argparse
import collections.abc
import dataclasses
import pathlib
import shutil

from . import hub, machine, outcomes, pending, runner
from .kinds import Action as Verb
from .worktree_kept import PROC, named_paths, why_kept, working_directories
from .worktree_states import WorktreeStale, brief


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Hands:
    """What an action changes the disk with: ``git``, and the deletion of a tree.

    Attributes:
        git: runs ``git``.
        delete: removes a directory and what is in it.
    """

    git: runner.Runner
    delete: collections.abc.Callable[[pathlib.Path], None]


def remove(hands: Hands, state: WorktreeStale) -> outcomes.Outcome:
    """Remove a directory; tell its repository when it was a linked worktree.

    The directory goes whatever it holds, the files git ignores and uncommitted
    ones included. A linked worktree's record in its repository is then pruned; an
    orphan, whose repository is gone, has none to prune.

    Args:
        hands: ``git`` and the deletion.
        state: the directory.

    Returns:
        ``Done``; a failed ``git`` raises, and ``outcomes.settled`` says it.
    """
    path = pathlib.Path(state.path)
    common = linked_common_dir(hands.git, path)
    hands.delete(path)
    if common:
        hands.git([f"--git-dir={common}", "worktree", "prune"])
    return outcomes.Done(do=Verb.REMOVE_WORKTREE)


def linked_common_dir(git: runner.Runner, path: pathlib.Path) -> str:
    """Find the repository a linked worktree belongs to.

    Args:
        git: runs ``git``.
        path: the directory.

    Returns:
        The repository's git directory, or nothing when the directory is no linked
        worktree or its repository is gone.
    """
    if not (path / ".git").is_file():
        return ""
    try:
        return git(
            ["-C", str(path), "rev-parse", "--path-format=absolute", "--git-common-dir"]
        ).strip()
    except outcomes.Failure:
        return ""


Act = collections.abc.Callable[[Hands, WorktreeStale], outcomes.Outcome]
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


def delete_tree(path: pathlib.Path) -> None:
    """Remove a directory and what is in it, saying a refusal as a failure.

    A refusal of the system raises ``outcomes.Failure``; what was removed stays so.

    Args:
        path: the directory.
    """
    outcomes.by_system(lambda: shutil.rmtree(path))


def untouched(path: pathlib.Path) -> None:
    """Stand for the deletion in a dry run.

    Args:
        path: the directory; not used.
    """


def run(hands: Hands, state: WorktreeStale) -> outcomes.Outcome:
    """Run the action the machine named for the directory.

    Args:
        hands: what the action changes the disk with: the real ones, or the dry ones.
        state: the directory.

    Returns:
        What happened.
    """
    return pending.run(
        machine.next_rule(state).do,
        lambda v: outcomes.settled(v, lambda: ACTIONS[v](hands, state)),
        lambda: brief(state),
    )


def said(outcome: outcomes.Outcome, past: str) -> str:
    """Say what happened to a directory.

    Args:
        outcome: what its action gave.
        past: ``removed`` for a run, ``would remove`` for a dry run.

    Returns:
        One line, after the directory.
    """
    if isinstance(outcome, outcomes.Failed):
        return f"failed: {outcome.message}"
    return past


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Keeping:
    """What keeps a directory: read once, before anything is removed.

    Attributes:
        cwds: the working directory of each process.
        named: the paths the environment file names.
    """

    cwds: collections.abc.Sequence[str]
    named: collections.abc.Set[str]


def read_keepers(env_file: str) -> Keeping:
    """Read what keeps a directory.

    Args:
        env_file: the ``--keep-env-file`` path, or empty for none.

    Returns:
        The processes' directories and the paths of the file. Nothing else of the
        file is kept, so no value of it can be printed. A file that cannot be read
        raises ``OSError``, which the callers say.
    """
    text = pathlib.Path(env_file).read_text() if env_file else ""
    return Keeping(cwds=working_directories(PROC), named=named_paths(text))


def reading(
    options: argparse.Namespace,
    then: collections.abc.Callable[[Keeping], int],
) -> int:
    """Read what keeps a directory and go on, or say the file cannot be read.

    Args:
        options: the command line; ``keep_env_file`` is the file or empty.
        then: what is done with what was read.

    Returns:
        What ``then`` gave, or 1 when the environment file cannot be read.
    """
    try:
        kept = read_keepers(options.keep_env_file)
    except OSError as bad:
        name = options.keep_env_file
        print(f"{name}: cannot read the environment file ({bad.strerror})")
        return 1
    return then(kept)


def clean_worktrees_command(
    options: argparse.Namespace, call: hub.Runner, git: hub.Runner
) -> int:
    """List the entries of a directory, or remove all but what something keeps.

    Everything in the directory goes (a clone, a linked worktree, an orphan, a plain
    directory), with the files it holds, except a symbolic link, a directory a process
    runs in, a directory whose path the ``--keep-env-file`` file names, and a clone a
    linked worktree that is there belongs to. Those are kept and said so. No PR, branch
    or change is judged.

    Args:
        options: the command line; ``repo`` is kept for the old call, ``directory``
            holds the entries, and they are removed only with ``--no-dry-run``.
        call: runs ``gh``; not used.
        git: runs ``git``.

    Returns:
        1 when a removal failed or the environment file cannot be read, else 0.
    """
    hands = Hands(git=git, delete=delete_tree) if options.no_dry_run else DRY
    finish = (hands, PAST[options.no_dry_run])
    directory = pathlib.Path(options.directory)
    return reading(options, lambda kept: report(options, directory, kept, finish))


DRY = Hands(git=dry, delete=untouched)
Finish = tuple[Hands, str]


def report(
    options: argparse.Namespace,
    directory: pathlib.Path,
    kept: Keeping,
    finish: Finish,
) -> int:
    """Deal with each entry of a directory, printing each outcome as it is known.

    Args:
        options: the command line.
        directory: what holds the entries.
        kept: what keeps an entry.
        finish: what the action changes the disk with, and the word for it.

    Returns:
        1 when a removal failed, else 0.
    """
    failed = False
    for path in entries(directory):
        text, bad = dispose(options, path, kept, finish)
        print(f"{path}: {text}", flush=True)
        failed = failed or bad
    return int(failed)


def stale(repo: str, options: argparse.Namespace, path: str) -> WorktreeStale:
    """Make the state of a directory that nothing keeps.

    Args:
        repo: the repository named on the command line.
        options: the command line.
        path: the directory.

    Returns:
        Its state, which carries the repository and the file named on the line.
    """
    return WorktreeStale(repo=repo, path=path, keep_env_file=options.keep_env_file)


def dispose(
    options: argparse.Namespace, path: pathlib.Path, kept: Keeping, finish: Finish
) -> tuple[str, bool]:
    """Keep a directory that something keeps; run the machine's action on the rest.

    Args:
        options: the command line.
        path: the directory.
        kept: what keeps an entry.
        finish: what the action changes the disk with, and the word for it.

    Returns:
        What was done, and whether it failed.
    """
    why = why_kept(path, kept.cwds, kept.named)
    if why:
        return f"kept: {why.value}", False
    hands, past = finish
    outcome = run(hands, stale(options.repo, options, str(path)))
    return said(outcome, past), isinstance(outcome, outcomes.Failed)


def entries(directory: pathlib.Path) -> collections.abc.Sequence[pathlib.Path]:
    """List the directories of a directory, by name.

    Args:
        directory: what holds the entries.

    Returns:
        Each directory in it, a symbolic link to one included.
    """
    return sorted(entry for entry in directory.iterdir() if entry.is_dir())


def is_checkout(path: pathlib.Path) -> bool:
    """Say whether a directory is a git checkout: a clone or a linked worktree.

    A clone has a ``.git`` directory and a linked worktree (an orphan too, whose
    repository is gone) a ``.git`` file, the test ``linked_common_dir`` reads.

    Args:
        path: the directory.

    Returns:
        Whether it holds a ``.git``; a plain directory, or a dot directory such as
        ``.ssh``, is no worktree and the sweep has no line for it.
    """
    return (path / ".git").exists()


def stale_across(
    options: argparse.Namespace, call: hub.Runner, git: hub.Runner
) -> collections.abc.Sequence[WorktreeStale]:
    """Find the entries of ``--worktrees`` that nothing keeps: the sweep's lines.

    Args:
        options: the command line.
        call: runs ``gh``; not used.
        git: runs ``git``; not used.

    Returns:
        The state of each checkout, in the order of the names; none without
        ``--worktrees``. A directory that is no git checkout has none.
        An environment file that cannot be read keeps every entry.
    """
    if not options.worktrees:
        return []
    try:
        kept = read_keepers(options.keep_env_file)
    except OSError:
        return []
    return [
        stale(options.repo[0], options, str(path))
        for path in entries(pathlib.Path(options.worktrees))
        if is_checkout(path) and why_kept(path, kept.cwds, kept.named) is None
    ]


def act_worktree_command(
    options: argparse.Namespace, call: hub.Runner, git: hub.Runner
) -> int:
    """Run the machine's action on one directory, if nothing keeps it.

    Args:
        options: the command line; ``path`` is the directory.
        call: runs ``gh``; not used.
        git: runs ``git``.

    Returns:
        1 when the directory is kept, the file cannot be read or the removal failed,
        else 0.
    """
    return reading(options, lambda kept: acted(options, git, kept))


def acted(options: argparse.Namespace, git: hub.Runner, kept: Keeping) -> int:
    """Remove one directory through the machine, unless something keeps it.

    Args:
        options: the command line; ``path`` is the directory.
        git: runs ``git``.
        kept: what keeps an entry.

    Returns:
        1 when the directory is kept or the removal failed, else 0.
    """
    why = why_kept(pathlib.Path(options.path), kept.cwds, kept.named)
    outcome = (
        None
        if why
        else run(
            Hands(git=git, delete=delete_tree),
            stale(options.repo, options, options.path),
        )
    )
    print(f"{options.path}: kept: {why.value}" if why else outcome)
    return int(why is not None or isinstance(outcome, outcomes.Failed))
