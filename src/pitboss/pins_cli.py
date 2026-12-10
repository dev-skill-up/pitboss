"""The command ``lint pins``: the inputs of CI that move under a passing commit.

``pitboss lint pins <file>... | --discover`` is ``bats check-pins`` (bats-lang/bats
``src/pins.bats``, pitboss#591) with the same rules and messages: a finding is
``file:line: <message>`` on standard error, an accepted exception
``file:line: unpinned: <reason>`` on standard output. The status is 0 clean, 1
refused, 2 for the usage, a file that cannot be read, or ``--discover`` with nothing
to check or outside a git repository (keyword: lint-pins).
"""

import argparse
import pathlib
import sys
from collections.abc import Sequence

from . import outcomes, runner
from .pins_files import FileOutcome, Readable, checked
from .pins_kinds import Finding, message
from .pins_tree import Run, Tree

DISCOVER = "--discover"
USAGE = "usage: pitboss lint pins <file>... | --discover"
# Tracked, or untracked and not ignored: a planted file is read, an ignored one not.
LISTING = (
    "ls-files",
    "-z",
    "--cached",
    "--others",
    "--exclude-standard",
    "--",
    ":(glob).github/workflows/*.yml",
    ":(glob).github/workflows/*.yaml",
    ":(glob).github/actions/*/action.yml",
    ":(glob).github/actions/*/action.yaml",
    ":(glob)**/package.json",
    ":(glob)**/ats2.bats",
    ":(glob)**/check-pins-fixture",
)
GIT_FAILED = (
    "error: pitboss lint pins --discover: git ls-files failed: is the current"
    " directory in a git repository?"
)
NOTHING = (
    "error: pitboss lint pins --discover: the repository has no workflow, action,"
    " package.json or ats2.bats to check"
)


def status(found: FileOutcome) -> int:
    """Say a file's status.

    Args:
        found: what it says.

    Returns:
        2 when it could not be read, 1 when it has a finding, else 0.
    """
    if not isinstance(found, Readable):
        return 2
    return int(any(isinstance(s, Finding) for s in found.said))


def show(found: FileOutcome) -> None:
    """Print what a file says: findings on standard error, exceptions on output.

    Args:
        found: what it says.
    """
    if not isinstance(found, Readable):
        print(f"error: pitboss lint pins: cannot read {found.name}", file=sys.stderr)
        return
    for said in found.said:
        if isinstance(said, Finding):
            print(f"{found.name}:{said.line}: {message(said)}", file=sys.stderr)
        else:
            print(f"{found.name}:{said.line}: unpinned: {said.reason}")


def check(run: Run) -> int:
    """Check every file of a run and print what each says.

    Args:
        run: the run.

    Returns:
        The worst status.
    """
    found = [checked(run, name) for name in run.names]
    for each in found:
        show(each)
    return max(map(status, found))


def refuse(text: str) -> int:
    """Say why nothing was checked.

    Args:
        text: why.

    Returns:
        2.
    """
    print(text, file=sys.stderr)
    return 2


def discover(tree: Tree, git: runner.Runner) -> int:
    """Check the files of CI inputs of the repository that git lists.

    Args:
        tree: where git runs.
        git: runs ``git``.

    Returns:
        The status.
    """
    try:
        listed = git(LISTING)
    except (outcomes.Failure, OSError):
        return refuse(GIT_FAILED)
    names = [name for name in listed.split("\0") if name]
    return check(Run(tree=tree, names=names)) if names else refuse(NOTHING)


def lint(tree: Tree, names: Sequence[str], git: runner.Runner) -> int:
    """Check the files named, or with ``--discover`` alone the files git lists.

    ``--discover`` beside a file, or twice, is the name of a file.

    Args:
        tree: where the files are.
        names: the arguments.
        git: runs ``git``.

    Returns:
        The status.
    """
    if list(names) == [DISCOVER]:
        return discover(tree, git)
    if not names:
        return refuse(USAGE)
    return check(Run(tree=tree, names=names))


def lint_command(
    options: argparse.Namespace, call: runner.Runner, git: runner.Runner
) -> int:
    """Run ``lint pins`` in the current directory.

    Args:
        options: the command line: the files, and how many times ``--discover``.
        call: unused.
        git: runs ``git``.

    Returns:
        The status.
    """
    names = [DISCOVER] * options.discover + options.files
    return lint(Tree(root=pathlib.Path(".")), names, git)
