"""The commands that count every open PR and ticket of the live repositories."""

import argparse
import dataclasses
import functools
from collections.abc import Callable, Mapping, Sequence

from . import census, kinds
from .readers import StatesReader
from .runner import Command, Runner
from .seen import Gates

LiveNames = Callable[[Runner, str], kinds.Unparseable | Sequence[str]]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Reading:
    """What the commands read the repositories by.

    Attributes:
        listing: reads one repository's states.
        live: reads the repositories of an owner that are not archived.
        issues: asks for the open issues of a repository.
    """

    listing: StatesReader
    live: LiveNames
    issues: Callable[[Runner, str], str]


def census_command(
    reading: Reading,
    options: argparse.Namespace,
    call: Runner,
    git: Runner,
) -> int:
    """Print the state every open PR and ticket of every live repository is in.

    Args:
        reading: what the repositories are read by.
        options: the command line; ``owner`` is read for its repositories that
            are not archived, unless ``--repo`` names them.
        call: runs ``gh``.
        git: unused.

    Returns:
        1 when any item is ``Unparseable``, else 0.
    """
    found = counted(reading, options, call)
    if isinstance(found, kinds.Unparseable):
        print(census.line(options.owner, found))
        return 1
    print("\n".join([*found.lines, *census.totals(found)]))
    return int(found.unparseable > 0)


def counted(
    reading: Reading, options: argparse.Namespace, call: Runner
) -> census.Counted | kinds.Unparseable:
    """Read every open PR and ticket of the repositories the command covers.

    Args:
        reading: what the repositories are read by.
        options: the command line; ``owner``, or ``--repo`` when given.
        call: runs ``gh``.

    Returns:
        What the census found, or the ``Unparseable`` list of repositories.
    """
    gates = Gates(hold=False, pressure=False, now=options.now())
    names = options.repo or reading.live(call, options.owner)
    if isinstance(names, kinds.Unparseable):
        return names
    return census.of_repos(
        names, lambda n: reading.listing(call, n, gates, reading.issues(call, n))
    )


def owner_command(
    reading: Reading,
    options: argparse.Namespace,
    call: Runner,
    git: Runner,
) -> int:
    """Print the count of items paused for the owner, and nothing else.

    Args:
        reading: what the repositories are read by.
        options: the command line; the repositories as for ``census``.
        call: runs ``gh``.
        git: unused.

    Returns:
        1 when an input cannot be read, so the count is not whole, else 0.
    """
    found = counted(reading, options, call)
    print(census.paused_line(found))
    return int(isinstance(found, kinds.Unparseable) or found.unparseable > 0)


def commands(reading: Reading) -> Mapping[str, Command]:
    """Name the commands of this module, with what they read the repositories by.

    Args:
        reading: what the repositories are read by.

    Returns:
        Each command by its word.
    """
    return {
        "census": functools.partial(census_command, reading),
        "owner-count": functools.partial(owner_command, reading),
    }
