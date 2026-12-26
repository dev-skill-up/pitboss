"""The command ``expand``: a template with each command's output under it."""

import argparse
import pathlib
import sys

from . import expansion, hub, outcomes


def expand_command(
    options: argparse.Namespace, call: hub.Runner, git: hub.Runner
) -> int:
    """Run the commands of a template and print it with each one's block.

    Args:
        options: the command line; ``template`` is a path.
        call: unused.
        git: runs ``git``, for the commit the commands ran at.

    Returns:
        The exit status, 1 when a command is refused.
    """
    text = pathlib.Path(options.template).read_text()
    head = git(["rev-parse", "HEAD"]).strip()
    try:
        print(expansion.expand(text, options.shell, head), end="")
    except outcomes.Refusal as refusal:
        print(f"expand: refused: {refusal}", file=sys.stderr)
        return 1
    return 0
