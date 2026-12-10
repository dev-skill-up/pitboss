"""The files ``lint pins`` reads, by their names as given (keyword: lint-pins)."""

import dataclasses
import pathlib
from collections.abc import Sequence


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Tree:
    """The directory the names of the files are read under.

    Attributes:
        root: the directory; ``.`` for the command line.
    """

    root: pathlib.Path


def exists(tree: Tree, path: str) -> bool:
    """Say whether a file is there.

    Args:
        tree: where.
        path: its name.

    Returns:
        Whether it is.
    """
    return (tree.root / path).exists()


def read(tree: Tree, path: str) -> str:
    """Read a file.

    Args:
        tree: where.
        path: its name.

    Returns:
        Its text.
    """
    return (tree.root / path).read_bytes().decode("utf-8", "replace")


def named(path: str, name: str) -> bool:
    """Say whether a path is a file of a name: the name, or ending in ``/`` and it.

    Args:
        path: the path.
        name: the file name.

    Returns:
        Whether it is.
    """
    return path == name or path.endswith("/" + name)


def lines_of(text: str) -> Sequence[str]:
    """Split a file into its lines; a newline at the end starts no line.

    Args:
        text: the file.

    Returns:
        The lines, without their newlines.
    """
    lines = text.split("\n")
    return lines[:-1] if lines[-1] == "" else lines


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Run:
    """One run: the tree, and every file it checks.

    Attributes:
        tree: where the files are.
        names: the files, as named: the relock caller, the markers and ``ats2.bats``
            are found among them.
    """

    tree: Tree
    names: Sequence[str]
