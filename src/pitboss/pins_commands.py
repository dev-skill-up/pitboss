"""The commands of a ``run:`` that ``lint pins`` refuses (keyword: lint-pins).

Only a word in the position of a command is one: the first of a line, or after
``-``, ``run:``, ``&&``, ``||``, ``|``, ``sudo``, ``then``, ``do``, ``else``,
``exec`` or a word ending in ``;``; a ``(`` before it is taken off.
"""

import dataclasses
import re
from collections.abc import Callable, Mapping, Sequence

from .pins_kinds import Hit, Rule
from .pins_text import BLANK, exact, indent_of, is_item

WORD = re.compile(r"[^ \t\r]+")
CONTINUES = frozenset(
    {"-", "run:", "&&", "||", "|", "sudo", "then", "do", "else", "exec"}
)
CHECKSUMS = ("sha256sum", "shasum", "sha512sum", "sha384sum", "b2sum")
INSTALLS = frozenset({"install", "i"})
FROZEN = "--frozen-lockfile"


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Step:
    """A line among the lines of its file.

    Attributes:
        lines: the file's lines.
        index: the line's, from 0.
    """

    lines: Sequence[str]
    index: int


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Word:
    """A word in the position of a command.

    Attributes:
        content: the content of its line.
        at: where it starts.
        stop: where it ends.
    """

    content: str
    at: int
    stop: int


def step_start(step: Step) -> int:
    """Find the line a step starts at.

    A line that starts a list item starts its step; another line's step starts at
    the nearest list item above it that is indented less than every line between.

    Args:
        step: the line.

    Returns:
        The index of the step's first line; 0 when none is found.
    """
    own = step.lines[step.index]
    if is_item(own.lstrip(BLANK)):
        return step.index
    floor = indent_of(own)
    for index in range(step.index - 1, -1, -1):
        text = step.lines[index]
        body = text.lstrip(BLANK)
        if body and indent_of(text) < floor and is_item(body):
            return index
        floor = min(floor, indent_of(text)) if body else floor
    return 0


def step_end(step: Step, start: int) -> int:
    """Find the line after a step: the next one indented as its list item or less.

    Args:
        step: a line of the step.
        start: the index of its first line.

    Returns:
        The index after its last line.
    """
    first = step.lines[start]
    depth = indent_of(first) if is_item(first.lstrip(BLANK)) else -1
    after = range(step.index + 1, len(step.lines))
    ends = (i for i in after if within(step.lines[i], depth))
    return next(ends, len(step.lines))


def within(text: str, depth: int) -> bool:
    """Say whether a line is not blank and indented ``depth`` or less.

    Args:
        text: the line.
        depth: the indent of a step's list item.

    Returns:
        Whether it is.
    """
    return bool(text.strip(BLANK)) and indent_of(text) <= depth


def step_checks(step: Step) -> bool:
    """Say whether the step of a line names a checksum tool.

    Args:
        step: the line.

    Returns:
        Whether it does.
    """
    start = step_start(step)
    end = step_end(step, start)
    text = "\n".join(step.lines[start:end])
    return any(tool in text for tool in CHECKSUMS)


def second_stop(word: Word) -> int | None:
    """Find the end of the word after a command when it is ``install`` or ``i``.

    A ``)`` or ``;`` that ends it is not part of it.

    Args:
        word: the command.

    Returns:
        Where the second word ends, none when it is another word or none.
    """
    second = WORD.search(word.content, word.stop)
    if second is None:
        return None
    stop = second.end() - (second.group()[-1] in ");")
    begin = second.start()
    return stop if word.content[begin:stop] in INSTALLS else None


def installs(word: Word, rule: Rule) -> Hit | None:
    """Refuse a command whose second word is ``install`` or ``i``.

    Args:
        word: the command.
        rule: the rule it breaks.

    Returns:
        The hit, from the command to its second word; none for another second word.
    """
    stop = second_stop(word)
    if stop is None:
        return None
    begin = word.at
    return Hit(rule=rule, span=word.content[begin:stop])


def lockless_install(word: Word, step: Step) -> Hit | None:
    """Refuse ``npm install`` and ``npm i``.

    Args:
        word: the command.
        step: unused.

    Returns:
        The hit, none for another npm command.
    """
    return installs(word, Rule.NPM_INSTALL)


def unfrozen_install(word: Word, step: Step) -> Hit | None:
    """Refuse ``pnpm install`` and ``pnpm i`` without ``--frozen-lockfile``.

    Args:
        word: the command.
        step: unused.

    Returns:
        The hit, none for another pnpm command or a frozen one.
    """
    end = word.stop
    if FROZEN in word.content[end:]:
        return None
    return installs(word, Rule.PNPM_UNFROZEN)


def package_pinned(text: str) -> bool:
    """Say whether an npx argument is ``name@`` an exact version.

    Args:
        text: the argument.

    Returns:
        Whether it is (a scope's leading ``@`` is not the version's).
    """
    sign = text.rfind("@")
    return sign > 0 and exact(text.rpartition("@")[2])


def unpinned_npx(word: Word, step: Step) -> Hit | None:
    """Refuse an ``npx`` whose first argument that is no flag has no exact version.

    Args:
        word: the command.
        step: unused.

    Returns:
        The hit, none for a pinned package or no argument.
    """
    for argument in WORD.finditer(word.content, word.stop):
        if not argument.group().startswith("-"):
            begin, end = word.at, argument.end()
            span = word.content[begin:end]
            return None if package_pinned(argument.group()) else hit_of(span)
    return None


def hit_of(span: str) -> Hit:
    """Refuse an ``npx`` of a package with no exact version.

    Args:
        span: from ``npx`` to the package.

    Returns:
        The hit.
    """
    return Hit(rule=Rule.NPX_UNPINNED, span=span)


def unchecked_download(word: Word, step: Step) -> Hit | None:
    """Refuse a ``curl`` or ``wget`` whose step names no checksum tool.

    Args:
        word: the command.
        step: its line.

    Returns:
        The hit, none for a checked download.
    """
    if step_checks(step):
        return None
    begin, end = word.at, word.stop
    return Hit(rule=Rule.UNCHECKED_DOWNLOAD, span=word.content[begin:end])


def other_command(word: Word, step: Step) -> Hit | None:
    """Pass any other command.

    Args:
        word: unused.
        step: unused.

    Returns:
        None.
    """
    return None


COMMANDS: Mapping[str, Callable[[Word, Step], Hit | None]] = {
    "npm": lockless_install,
    "pnpm": unfrozen_install,
    "npx": unpinned_npx,
    "curl": unchecked_download,
    "wget": unchecked_download,
}


def first_command(content: str, step: Step) -> Hit | None:
    """Find the first refused command among the words of a line.

    Args:
        content: the line's content.
        step: the line.

    Returns:
        The hit, none when no command is refused.
    """
    command = True
    for seen in WORD.finditer(content):
        text = seen.group().lstrip("(") if command else seen.group()
        word = Word(content=content, at=seen.end() - len(text), stop=seen.end())
        hit = COMMANDS.get(text, other_command)(word, step) if command else None
        if hit is not None:
            return hit
        command = not text or text in CONTINUES or text.endswith(";")
    return None
