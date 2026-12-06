"""What the edge runs ``gh`` with, and the one read of a REST path."""

import argparse
from collections.abc import Callable, Sequence
from typing import Protocol

from . import outcomes


class Runner(Protocol):
    """Runs a program."""

    def __call__(self, args: Sequence[str]) -> str:
        """Run with arguments.

        Args:
            args: the arguments after the program.

        Returns:
            Standard output.
        """


# A command of the command line: its options, and what runs ``gh`` and ``git``.
Command = Callable[[argparse.Namespace, Runner, Runner], int]


def get(run: Runner, path: str) -> str:
    """Read one REST path, every page, as text.

    Args:
        run: runs ``gh``.
        path: the path under the API root.

    Returns:
        What ``gh`` printed, or what it said when it failed: the parser reads either,
        and text that is no answer is an ``Unparseable`` that quotes it.
    """
    try:
        return run(["api", "--paginate", "--slurp", path])
    except outcomes.Failure as failure:
        return failure.message
