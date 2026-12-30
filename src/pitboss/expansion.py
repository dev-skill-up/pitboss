"""Expand a template of shell commands into the blocks the parser reads.

A line that starts with ``$ `` is a command. Its block is the command as written
and what it printed, in a fence whose opening line carries the digest the parser
(``digests.collapse``) checks, so a block a person typed is told from one made here.

The pull request API stores some texts as others, and the digest would no longer be
the block's: a character of each is written by its code in an output, and a command
that holds one is refused (keyword: stored-as-is). A control character an output
writes out (a backslash, ``u001b``) is stored as printed: only ``gh`` reads it as
another text, and the digest is the same for both (``digests``, keyword: gh-caret).
"""

import io
import re
import unicodedata
from collections.abc import Callable, Iterable

from .digests import text_digest
from .outcomes import Refusal

MARK = "pitboss-expand"
PROMPT = "$ "
NO_NEWLINE = "\\ No newline at end of output\n"
CODED = "\\ Written as \\u{code}: the pull request API changes it\n"
MIN_FENCE = 3
TICKS = re.compile(r"`+")
HEAD = re.compile(r"[0-9a-f]{40}")
# The API was seen to change U+00A0, U+001B and U+FEFF: every white space but the
# space and a line's own and every control or format character is taken as they are.
UNSEEN = {"Cc", "Cf", "Zs", "Zl", "Zp"}
SEEN = " \t\n\r"
# It was seen to change ``<link`` and ``<Source`` (every tag that loads a resource is
# taken as they are), a line that starts with ``recheck``, ``@dependabot`` with a
# command and the opener of a Markdown image, whose exclamation mark it dropped,
# also in a pattern (``(?![``, ``(?<![``); a mark before anything else stays. The
# last character of a match is the one written by its code.
CHANGED = re.compile(
    r"<(?=(?:link|source|img|image|video|audio|track|iframe|embed|object|input)\b)"
    r"|^[ \t]*r(?=echeck\b)"
    r"|@(?=dependabot\b)"
    r"|!(?=\[)",
    re.IGNORECASE | re.MULTILINE,
)
# It was seen to change an address with 132 characters or more before a space (one of
# 156 stayed). It is matched after the others are coded: a code makes it longer.
ADDRESS = re.compile(r"https?:(?=//\S{122})", re.IGNORECASE)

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


def coded_last(found: re.Match[str]) -> str:
    """Write the last character of a match by its code.

    Args:
        found: the match.

    Returns:
        The match, its last character written by its code.
    """
    return found[0][:-1] + coded(found[0][-1])


def storable(text: str) -> str:
    """Write a text so that the pull request API stores it as written.

    Args:
        text: the text.

    Returns:
        The text, each character the API changes written by its code.
    """
    shown = "".join(
        c if c in SEEN or unicodedata.category(c) not in UNSEEN else coded(c)
        for c in text
    )
    return ADDRESS.sub(coded_last, CHANGED.sub(coded_last, shown))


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


def lines_of(template: str) -> Iterable[str]:
    """Split a template where the parser does, at a line feed alone.

    Args:
        template: the text.

    Returns:
        Its lines, each with its line feed.
    """
    return io.StringIO(template, newline="\n")


def check(template: str) -> None:
    """Refuse a template whose blocks the API would not store as written.

    Args:
        template: the text.

    Raises:
        Refusal: a command holds what the pull request API changes.
    """
    for line in lines_of(template):
        if line.startswith(PROMPT) and storable(line) != line:
            raise Refusal(
                "a command holds what the pull request API changes, a character of"
                f" it written here by its code: {storable(command_of(line))}"
                " (a redirect is kept with a space after its <)"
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
    for line in lines_of(template):
        command = command_of(line)
        out.append(
            block(command, shell(command), head) if line.startswith(PROMPT) else line
        )
    return "".join(out)
