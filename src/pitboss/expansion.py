"""Expand a template of shell commands into the blocks the parser reads.

A line that starts with ``$ `` is a command. Its block is the command as written
and what it printed, in a fence whose opening line carries the digest the parser
(``digests.collapse``) checks, so a block a person typed is told from one made here.

The pull request API stores some characters as others, and the digest would no longer
be the block's: an output's are written by their code, and a command that holds one
is refused (keyword: stored-as-is).
"""

import re
import unicodedata
from collections.abc import Callable

from .digests import text_digest
from .outcomes import Refusal

MARK = "pitboss-expand"
PROMPT = "$ "
NO_NEWLINE = "\\ No newline at end of output\n"
CODED = "\\ Written as \\u{code}: characters the pull request API changes\n"
MIN_FENCE = 3
TICKS = re.compile(r"`+")
HEAD = re.compile(r"[0-9a-f]{40}")
# The API was seen to change U+00A0, U+001B, ``<link`` and ``<Source``. Every white
# space but the space and a line's own, every control character and every tag that
# loads a resource is taken as they are.
UNSEEN = {"Cc", "Cf", "Zs", "Zl", "Zp"}
SEEN = " \t\n\r"
LOADING = re.compile(
    r"<(?=(?:link|source|img|image|video|audio|track|iframe|embed|object|input)\b)",
    re.IGNORECASE,
)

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


def coded(character: str) -> str:
    """Write a character by its code.

    Args:
        character: the character.

    Returns:
        ``\\u{...}``, the code in hex digits.
    """
    return f"\\u{{{ord(character):x}}}"


def storable(text: str) -> str:
    """Write a text so that the pull request API stores it as written.

    Args:
        text: the text.

    Returns:
        The text, each character the API changes written by its code.
    """
    shown = (
        c if c in SEEN or unicodedata.category(c) not in UNSEEN else coded(c)
        for c in text
    )
    return coded("<").join(LOADING.split("".join(shown)))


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
    kept = storable(ended)
    inside = f"{PROMPT}{command}\n{kept}{CODED if kept != ended else ''}"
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


def check(template: str) -> None:
    """Refuse a template whose blocks the API would not store as written.

    Args:
        template: the text.

    Raises:
        Refusal: a command holds a character the pull request API changes.
    """
    for line in template.split("\n"):
        if line.startswith(PROMPT) and storable(line) != line:
            raise Refusal(
                "a command holds a character the pull request API changes, written"
                f" here by its code: {storable(command_of(line))}"
            )


def expand(template: str, shell: Shell, head: str) -> str:
    """Run each command of a template and write its block in its place.

    Args:
        template: the text; a line starting ``$ `` is a command. None is run when
            ``check`` refuses one.
        shell: runs a command and gives what it printed.
        head: the commit the commands run at, or empty.

    Returns:
        The text with each command line replaced by its block.
    """
    check(template)
    out: list[str] = []
    for line in template.splitlines(keepends=True):
        command = command_of(line)
        out.append(
            block(command, shell(command), head) if line.startswith(PROMPT) else line
        )
    return "".join(out)
