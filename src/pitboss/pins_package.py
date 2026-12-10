"""The rules of ``lint pins`` for a ``package.json`` (keyword: lint-pins).

A dependency is at an exact version, a git commit or a ``workspace:`` package, one
to a line; a ``package.json`` with dependencies has a lock beside it, or is a member
of a pnpm workspace whose root holds ``pnpm-lock.yaml`` (keyword: pnpm workspace
lock). A ``check-pins-fixture`` at or above it exempts it (keyword:
check-pins-fixture). Directories are walked by the path as named: up one directory at
a time, to the top of the path, the root or a ``..``.
"""

import dataclasses
import re
from collections.abc import Iterator, Sequence

from .pins_kinds import Accepted, Finding, Hit, Rule, Said, found
from .pins_tree import Run, Tree, exists, lines_of, read
from .pins_text import BLANK, exact

PACKAGE = "package.json"
MARKER = "check-pins-fixture"
LOCKS = (
    "package-lock.json",
    "npm-shrinkwrap.json",
    "pnpm-lock.yaml",
    "yarn.lock",
    "bun.lock",
)
SECTION = re.compile(
    r'"(?:dependencies|devDependencies|optionalDependencies)"[ \t\r]*:[ \t\r]*\{'
)
PAIR = re.compile(r'"[^"]*"[ \t\r]*:[ \t\r]*')
COMMIT = re.compile(r"github:.*#[0-9a-f]{40}")
QUOTE = '"'
STRING = re.compile(r'"([^"]*)"')
# The top of a path: the current directory, or the root.
TOPS = frozenset({"", "/"})
WORKSPACE = "pnpm-workspace.yaml"


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Packaged:
    """The walk over a ``package.json``.

    Attributes:
        said: the findings so far.
        count: the dependencies so far.
        inside: whether the walk is inside a dependencies section.
    """

    said: Sequence[Said]
    count: int
    inside: bool


def parent_of(directory: str) -> str | None:
    """Name the directory above one.

    Args:
        directory: a directory, ending with ``/``, or empty for the current one.

    Returns:
        Its parent, none at the top of the path, the root or a ``..``.
    """
    if directory in TOPS:
        return None
    start = directory[:-1].rfind("/") + 1
    return None if directory[start:-1] == ".." else directory[:start]


def ancestors(directory: str) -> Iterator[str]:
    """Walk up from a directory, itself first.

    Args:
        directory: where to start.

    Yields:
        Each directory, nearest first.
    """
    at: str | None = directory
    while at is not None:
        yield at
        at = parent_of(at)


def first_line(text: str) -> str:
    """Take a file's first line.

    Args:
        text: the file.

    Returns:
        Its first line.
    """
    return text.split("\n", 1)[0]


def dependency_ok(value: str) -> bool:
    """Say whether a dependency is exact, a git commit or a ``workspace:`` package.

    Args:
        value: the version, its quotes off.

    Returns:
        Whether it is.
    """
    commit = COMMIT.fullmatch(value) is not None
    return exact(value) or value.startswith("workspace:") or commit


def dependency_hit(content: str) -> Hit | None:
    """Read a line inside a dependencies section: ``"name": "version"``.

    Args:
        content: the line's content.

    Returns:
        The hit, none for an exact dependency.
    """
    pair = PAIR.match(content)
    start = len(content) if pair is None else pair.end()
    value = content[start:]
    if value and not value.startswith(QUOTE):
        return Hit(rule=Rule.INEXACT_DEPENDENCY, span=content)
    quoted = STRING.match(value)
    if pair is None or quoted is None:
        return Hit(rule=Rule.CROWDED_DEPENDENCIES)
    if dependency_ok(quoted.group(1)):
        return None
    stop = start + quoted.end()
    return Hit(rule=Rule.INEXACT_DEPENDENCY, span=content[:stop])


def inside_line(state: Packaged, line: int, content: str) -> Packaged:
    """Walk a line inside a dependencies section.

    Args:
        state: the walk.
        line: the line's number.
        content: its content.

    Returns:
        The walk after it.
    """
    if content.startswith("}"):
        return dataclasses.replace(state, inside=False)
    said = [*state.said, *found(line, dependency_hit(content))]
    return Packaged(said=said, count=state.count + 1, inside=True)


def outside_line(state: Packaged, line: int, content: str) -> Packaged:
    """Walk a line outside a dependencies section: the start of one.

    Args:
        state: the walk.
        line: the line's number.
        content: its content.

    Returns:
        The walk after it.
    """
    section = SECTION.match(content)
    if section is None:
        return state
    stop = section.end()
    rest = content[stop:].lstrip(BLANK)
    if not rest:
        return dataclasses.replace(state, inside=True)
    if rest.startswith("}"):
        return state
    said = [*state.said, Finding(line=line, rule=Rule.CROWDED_DEPENDENCIES)]
    return Packaged(said=said, count=state.count + 1, inside=False)


def package_walk(lines: Sequence[str]) -> Packaged:
    """Walk the lines of a ``package.json``; it is read by lines, not parsed.

    Args:
        lines: the lines.

    Returns:
        The findings and the dependencies.
    """
    state = Packaged(said=(), count=0, inside=False)
    for number, text in enumerate(lines, 1):
        content = text.strip(BLANK)
        walker = inside_line if state.inside else outside_line
        state = walker(state, number, content) if content else state
    return state


def workspace_lock(tree: Tree, directory: str) -> bool:
    """Say whether the nearest pnpm workspace root at or above a directory is locked.

    Args:
        tree: where.
        directory: the directory of the ``package.json``.

    Returns:
        Whether that root holds ``pnpm-lock.yaml``; false for no root.
    """
    holding = (a for a in ancestors(directory) if exists(tree, a + WORKSPACE))
    root = next(holding, None)
    return root is not None and exists(tree, root + "pnpm-lock.yaml")


def has_lock(tree: Tree, directory: str) -> bool:
    """Say whether a ``package.json``'s dependencies are locked.

    Args:
        tree: where.
        directory: its directory.

    Returns:
        Whether a lock is beside it, or at its workspace's root.
    """
    beside = any(exists(tree, directory + lock) for lock in LOCKS)
    return beside or workspace_lock(tree, directory)


def marker_exemption(tree: Tree, directory: str) -> Accepted | None:
    """Find the fixture marker that exempts a ``package.json``: the nearest above.

    Args:
        tree: where.
        directory: its directory.

    Returns:
        The exemption at line 1, none for no marker, an unreadable one or one with no
        reason (which is a finding of its own).
    """
    marked = (a for a in ancestors(directory) if exists(tree, a + MARKER))
    nearest = next(marked, None)
    if nearest is None:
        return None
    try:
        reason = first_line(read(tree, nearest + MARKER)).strip(BLANK)
    except OSError:
        return None
    return Accepted(line=1, reason=reason) if reason else None


def package_said(run: Run, name: str, text: str) -> Sequence[Said]:
    """Check a ``package.json``.

    Args:
        run: the run.
        name: the file.
        text: its text.

    Returns:
        What it says.
    """
    directory = name.removesuffix(PACKAGE)
    exemption = marker_exemption(run.tree, directory)
    if exemption is not None:
        return [exemption]
    walked = package_walk(lines_of(text))
    if walked.count and not has_lock(run.tree, directory):
        return [*walked.said, Finding(line=1, rule=Rule.NO_LOCK)]
    return walked.said
