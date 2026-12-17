"""The real git repositories and the directory the clean-worktrees tests share."""

import functools
import os
import pathlib
import subprocess
import tempfile
import unittest
from collections.abc import Sequence

from pitboss import cli, hub

from .cliworld import run

GIT = functools.partial(hub.call_program, "git")
SECRET = "hunter2-token-value"


def no_gh(args: Sequence[str]) -> str:
    """Stand for ``gh``: the command reads no PR, so any call is an error.

    Args:
        args: the arguments of ``gh``.

    Returns:
        Never.

    Raises:
        AssertionError: always.
    """
    raise AssertionError(f"gh was called with {args}")  # pragma: no cover


def git_in(where: pathlib.Path, *args: str) -> str:
    """Run a real ``git`` in a directory.

    Args:
        where: the directory.
        *args: the git command and its arguments.

    Returns:
        What it printed.
    """
    return subprocess.run(
        ["git", "-C", str(where), "-c", "user.name=t", "-c", "user.email=t@t", *args],
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, "TMPDIR": str(where)},
    ).stdout


def scratch(case: unittest.TestCase) -> pathlib.Path:
    """Make a directory that goes when the test ends.

    Args:
        case: the test.

    Returns:
        The directory.
    """
    holder = tempfile.TemporaryDirectory()
    case.addCleanup(holder.cleanup)
    return pathlib.Path(holder.name).resolve()


def world(case: unittest.TestCase) -> tuple[pathlib.Path, pathlib.Path]:
    """Make a directory holding every kind of entry, real git where git is named.

    Args:
        case: the test.

    Returns:
        The directory of worktrees, and the repository the worktrees belong to.
    """
    parent = scratch(case)
    remote, home, root = parent / "remote", parent / "home", parent / "root"
    for directory in (remote, root):
        directory.mkdir()
    made_by_git(parent, remote, home, root)
    made_by_hand(root)
    return root, home


def made_by_git(
    parent: pathlib.Path, remote: pathlib.Path, home: pathlib.Path, root: pathlib.Path
) -> None:
    """Make the clone of a remote, and the entries only git makes.

    Args:
        parent: the directory that holds the remote and the clone.
        remote: the repository the clones come from.
        home: the clone that owns the linked worktrees.
        root: the directory of worktrees.
    """
    steps = [
        (remote, ("init", "-q", "-b", "main")),
        (remote, ("commit", "-q", "--allow-empty", "-m", "first")),
        (parent, ("clone", "-q", str(remote), str(home))),
        (home, ("worktree", "add", "-q", "-b", "work", str(root / "dirty"))),
        (root / "dirty", ("commit", "-q", "--allow-empty", "-m", "unpushed")),
        (home, ("worktree", "add", "-q", "--detach", str(root / "clean"), "main")),
        (parent, ("clone", "-q", str(remote), str(root / "clone"))),
    ]
    for where, args in steps:
        git_in(where, *args)


def made_by_hand(root: pathlib.Path) -> None:
    """Make the entries git does not: a plain directory, an orphan, files.

    Args:
        root: the directory of worktrees.
    """
    for name in ("plain", "orphan"):
        (root / name).mkdir()
    files = {
        "dirty/x": "x",
        "clone/y": "y",
        "plain/z": "z",
        "orphan/.git": "gitdir: /nowhere/.git/worktrees/o\n",
    }
    for name, text in files.items():
        (root / name).write_text(text)


def left(root: pathlib.Path) -> Sequence[str]:
    """List what is left in a directory.

    Args:
        root: the directory.

    Returns:
        The names of its entries, sorted.
    """
    return sorted(entry.name for entry in root.iterdir())


def naming(case: unittest.TestCase, path: pathlib.Path) -> pathlib.Path:
    """Write an environment file that names one path.

    Args:
        case: the test.
        path: the path.

    Returns:
        The file.
    """
    env = scratch(case) / "e.env"
    env.write_text(f"K={path}\n")
    return env


def pitboss(command: str, path: pathlib.Path, *flags: str) -> tuple[int, str]:
    """Run a command on a directory with real ``git`` and no ``gh``.

    Args:
        command: ``clean-worktrees`` or ``act-worktree``.
        path: the directory.
        *flags: more of the command line.

    Returns:
        The status and what it printed.
    """
    return run(cli.main, command, "o/r", str(path), *flags, call=no_gh, git=GIT)
