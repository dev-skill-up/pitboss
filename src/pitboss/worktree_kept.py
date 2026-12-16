"""What keeps a directory of the one ``clean-worktrees`` scans.

(keyword: clean-worktrees) Only three things keep one: it is a symbolic link, a process
runs in it, or the environment file named by ``--keep-env-file`` names its path. No
branch, PR or change is judged (pitboss#695): the active worker's tree is the one that
matters, and it is found by what runs in it.
"""

import collections.abc
import enum
import os
import pathlib
import re


class Kept(enum.Enum):
    """Why a directory is kept.

    Attributes:
        LINK: it is a symbolic link; what it points to is not in the directory.
        IN_USE: a process has its working directory in it.
        NAMED: the environment file names a path that is it or is in it.
    """

    LINK = "a symbolic link"
    IN_USE = "a process runs in it"
    NAMED = "its path is named by the environment file"


PROC = pathlib.Path("/proc")

# What separates the parts of a value that may each be a path: a PATH, a list, quotes.
SEPARATORS = re.compile(r"""[\s:,;"'=]+""")


def named_paths(text: str) -> collections.abc.Set[str]:
    """Read the absolute paths in the values of an environment file.

    Only the paths are returned, never a value, so nothing the file holds can be
    printed by what uses them.

    Args:
        text: the file, lines of ``KEY=VALUE`` (``export`` before the key is allowed;
            blank lines, comments and lines with no ``=`` hold nothing).

    Returns:
        Each absolute path, as a normalized path, once.
    """
    values = (
        line.split("=", 1)[1]
        for line in map(str.strip, text.splitlines())
        if "=" in line and not line.startswith("#")
    )
    return frozenset(
        os.path.normpath(part)
        for value in values
        for part in SEPARATORS.split(value)
        if part.startswith("/")
    )


def holds(directory: str, path: str) -> bool:
    """Say whether a path is a directory or is in it.

    Args:
        directory: a normalized absolute path.
        path: a normalized absolute path.

    Returns:
        Whether ``path`` is ``directory`` or below it.
    """
    return path == directory or path.startswith(directory.rstrip("/") + "/")


def working_directories(proc: pathlib.Path) -> collections.abc.Sequence[str]:
    """Read the working directory of every process the system lets be read.

    Args:
        proc: the directory of the processes, ``/proc``.

    Returns:
        Each one that can be read; a process that ended or is not ours is skipped.
    """
    found = []
    for link in proc.glob("[0-9]*/cwd"):
        try:
            found.append(os.readlink(link))
        except OSError:
            continue
    return found


def why_kept(
    path: pathlib.Path,
    cwds: collections.abc.Sequence[str],
    named: collections.abc.Set[str],
) -> Kept | None:
    """Find what keeps a directory.

    Args:
        path: the directory.
        cwds: the working directory of each process (``working_directories``).
        named: the paths the environment file names (``named_paths``).

    Returns:
        The reason, or none when the directory may go.
    """
    if path.is_symlink():
        return Kept.LINK
    here = os.path.realpath(path)
    if any(holds(here, cwd) for cwd in cwds):
        return Kept.IN_USE
    if any(holds(here, name) for name in named):
        return Kept.NAMED
    return None
