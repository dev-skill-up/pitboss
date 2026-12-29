"""What the edge runs ``gh`` with, and the one read of a REST path."""

import argparse
import json
from collections.abc import Callable, Sequence
from typing import Protocol

from . import outcomes
from .bad import failed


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

# The flag ``gh api`` names when it refuses to print a text with escape sequences.
ALLOW = "--allow-escape-sequences"


def answered(run: Runner, args: Sequence[str], path: str) -> str:
    """Run ``gh`` on one REST path, saying a failure as the parser reads it.

    Args:
        run: runs ``gh``.
        args: the arguments of ``gh``.
        path: the path under the API root, named in a failure.

    Returns:
        What ``gh`` printed, or, when it failed, what it said with the path
        (``bad.failed``), which the parser reads as an ``Unread`` (pitboss#690).
    """
    try:
        return run(args)
    except outcomes.Failure as failure:
        return failed(path, failure.message)


def get(run: Runner, path: str) -> str:
    """Read one REST path, every page, as text.

    Args:
        run: runs ``gh``.
        path: the path under the API root.

    Returns:
        What ``gh`` printed, or what it said when it failed (``answered``).
    """
    return answered(run, ["api", "--paginate", "--slurp", path], path)


def first_page(run: Runner, path: str) -> str:
    """Read the first page of one REST path, and no other, as text.

    ``gh`` slurps only with ``--paginate``, which reads every page.

    Args:
        run: runs ``gh``.
        path: the path under the API root.

    Returns:
        The page in a list, as ``get`` answers it, or what ``gh`` said when it
        failed (``answered``).
    """
    return answered(lambda args: f"[{run(args)}]", ["api", path], path)


def whole(run: Runner, args: Sequence[str]) -> str:
    """Run ``gh api`` for a text that may hold terminal escape sequences.

    The flag is given only when ``gh`` names it: a ``gh`` from before it printed such
    a text as it is, and fails on a flag it does not know (pitboss#743).

    Args:
        run: runs ``gh``.
        args: the arguments of ``gh``, the path last.

    Returns:
        What ``gh`` printed, escape sequences included.

    Raises:
        outcomes.Failure: ``gh`` failed, and not for an escape sequence.
    """
    try:
        return run(args)
    except outcomes.Failure as failure:
        if ALLOW not in failure.message:
            raise
    return run([*args[:-1], ALLOW, args[-1]])


def text(run: Runner, path: str) -> str:
    """Read one REST path whose answer is text, not JSON (a job's log).

    Args:
        run: runs ``gh``.
        path: the path under the API root.

    Returns:
        The text, escape sequences included (``whole``), as one object
        ``{"text": ...}``, slurped as ``get`` answers, or what ``gh`` said when it
        failed (``answered``).
    """
    return answered(
        lambda args: json.dumps([{"text": whole(run, args)}]), ["api", path], path
    )
