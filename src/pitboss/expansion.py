"""Expand a template of shell commands into the blocks the parser reads.

A line that starts with ``$ `` is a command. Its block is the command as written
and what it printed, in a fence whose opening line carries the digest the parser
(``digests.collapse``) checks, so a block a person typed is told from one made here.
"""

import re
from collections.abc import Callable

from .digests import text_digest

MARK = "pitboss-expand"
PROMPT = "$ "
NO_NEWLINE = "\\ No newline at end of output\n"
MIN_FENCE = 3
TICKS = re.compile(r"`+")
HEAD = re.compile(r"[0-9a-f]{40}")

Shell = Callable[[str], str]


def fence_of(inside: str) -> str:
    """Make a fence no line of the contents can close.

    Args:
        inside: the lines between the fences.

    Returns:
        Backticks, longer than any run in the contents.
    """
    longest = max((len(t) for t in TICKS.findall(inside)), default=0)
    return "`" * max(MIN_FENCE, longest + 1)


def block(command: str, output: str, head: str) -> str:
    """Write the block of one command.

    Args:
        command: the command, as written after the prompt.
        output: what it printed, standard output and standard error together.
        head: the commit it ran at, 40 hex digits, or empty.

    Returns:
        The fenced block, which ``digests.collapse`` says as ``$ command``.
    """
    ended = output if output.endswith("\n") or not output else output + NO_NEWLINE
    inside = f"{PROMPT}{command}\n{ended}"
    named = f" head={head}" if HEAD.fullmatch(head) else ""
    fence = fence_of(inside)
    return f"{fence}{MARK} sha256={text_digest(inside)}{named}\n{inside}{fence}\n"


def command_of(line: str) -> str:
    """Read the command of a line that starts with the prompt.

    Args:
        line: the line.

    Returns:
        The command, as written after the prompt.
    """
    return line.removeprefix(PROMPT).rstrip("\n")


def expand(template: str, shell: Shell, head: str) -> str:
    """Run each command of a template and write its block in its place.

    Args:
        template: the text; a line starting ``$ `` is a command.
        shell: runs a command and gives what it printed.
        head: the commit the commands run at, or empty.

    Returns:
        The text with each command line replaced by its block.
    """
    out: list[str] = []
    for line in template.splitlines(keepends=True):
        command = command_of(line)
        out.append(
            block(command, shell(command), head) if line.startswith(PROMPT) else line
        )
    return "".join(out)
