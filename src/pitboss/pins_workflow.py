"""The walk of ``lint pins`` over a workflow or an action (keyword: lint-pins).

Each line is read for a ``uses:``, a runner label or a version, then a refused
command, then (when ``ats2.bats`` is among the files) a tarball or a digest. A
``# unpinned: <reason>`` on the line, or on a comment line above it with only comment
lines between, accepts what the line breaks; one that accepts nothing is a finding.
"""

import dataclasses
import re
from collections.abc import Callable, Sequence

from .pins_commands import Step, first_command
from .pins_keys import CLOSED, Opened, key_rule
from .pins_kinds import Accepted, Finding, Hit, Rule, Said, found
from .pins_text import BLANK, Parts, parts_of, pinned
from .pins_text import uses_rest, uses_value

EXCEPTION = "unpinned:"

DIGEST = re.compile(r"[0-9a-f]{64}")
TARBALL = "ATS2-Postiats"
LineRule = Callable[[str], Hit | None]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Walk:
    """What the walk carries from a line to the next.

    Attributes:
        opened: the block the lines above opened.
        pending: an exception on a comment line above, none for none.
    """

    opened: Opened
    pending: Accepted | None


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Seen:
    """A line, read.

    Attributes:
        step: the line among its file's.
        parts: its parts.
        inline: the exception of its comment, or the finding of one with no reason.
    """

    step: Step
    parts: Parts
    inline: Accepted | Finding | None


START = Walk(opened=CLOSED, pending=None)


def uses_rule(text: str) -> Hit | None:
    """Read a ``uses:`` line: a full commit and a comment saying its version.

    Args:
        text: the line.

    Returns:
        The hit, none for another line, a local action or a pinned one.
    """
    rest = uses_rest(text)
    if rest is None:
        return None
    value, comment = uses_value(rest)
    if value.startswith("./"):
        return None
    if not pinned(value):
        return Hit(rule=Rule.USES_UNPINNED, span=value)
    if comment[1:].strip(BLANK):
        return None
    return Hit(rule=Rule.USES_UNCOMMENTED, span=value)


def ats2_named_rule(text: str) -> Hit | None:
    """Refuse a line, not a ``uses:``, that names the ATS2 tarball or a digest.

    Args:
        text: the line.

    Returns:
        The hit, from the line's first word to its end.
    """
    if uses_rest(text) is not None:
        return None
    if TARBALL not in text and DIGEST.search(text) is None:
        return None
    return Hit(rule=Rule.ATS2_NAMED, span=text.lstrip(BLANK))


def no_line_rule(text: str) -> Hit | None:
    """Pass every line: no ``ats2.bats`` is among the files.

    Args:
        text: unused.

    Returns:
        None.
    """
    return None


def unused(pending: Accepted | None) -> Sequence[Said]:
    """Refuse an exception that exempted nothing.

    Args:
        pending: the exception, none for none.

    Returns:
        Its finding, or nothing.
    """
    if pending is None:
        return []
    return [Finding(line=pending.line, rule=Rule.UNUSED_EXCEPTION)]


def blank_line(state: Walk, seen: Seen, extra: LineRule) -> tuple[Walk, Sequence[Said]]:
    """Walk a blank line: an exception above it exempts nothing.

    Args:
        state: the walk.
        seen: unused.
        extra: unused.

    Returns:
        The walk after it, and what it says.
    """
    return Walk(opened=state.opened, pending=None), unused(state.pending)


def comment_line(
    state: Walk, seen: Seen, extra: LineRule
) -> tuple[Walk, Sequence[Said]]:
    """Walk a comment line: an exception on it is the one of the next line.

    Args:
        state: the walk.
        seen: the line.
        extra: unused.

    Returns:
        The walk after it, and what it says.
    """
    if isinstance(seen.inline, Accepted):
        return Walk(opened=state.opened, pending=seen.inline), unused(state.pending)
    return state, [] if seen.inline is None else [seen.inline]


def line_hit(state: Walk, seen: Seen, extra: LineRule) -> tuple[Hit | None, Opened]:
    """Find what a line breaks: a ``uses:``, a key, a command, then the extra rule.

    Args:
        state: the walk.
        seen: the line.
        extra: the rule of a tarball or a digest, when one applies.

    Returns:
        The hit, and the block open after the line.
    """
    text = seen.step.lines[seen.step.index]
    uses = uses_rule(text)
    if uses is not None:
        return uses, state.opened
    hit, opened = key_rule(seen.parts, state.opened)
    return hit or first_command(seen.parts.content, seen.step) or extra(text), opened


def code_line(state: Walk, seen: Seen, extra: LineRule) -> tuple[Walk, Sequence[Said]]:
    """Walk a line of code: what it breaks, unless an exception accepts it.

    Args:
        state: the walk.
        seen: the line.
        extra: the rule of a tarball or a digest, when one applies.

    Returns:
        The walk after it, and what it says.
    """
    hit, opened = line_hit(state, seen, extra)
    after = Walk(opened=opened, pending=None)
    reasonless = [seen.inline] if isinstance(seen.inline, Finding) else []
    own = seen.inline if isinstance(seen.inline, Accepted) else None
    if hit is None:
        return after, [*reasonless, *unused(state.pending), *unused(own)]
    cover = state.pending or own
    said = found(seen.step.index + 1, hit) if cover is None else [cover]
    return after, [*reasonless, *said]


def exception_of(comment: str, line: int) -> Accepted | Finding | None:
    """Read a ``# unpinned: <reason>`` comment.

    Args:
        comment: the comment of a line.
        line: the number of the line.

    Returns:
        The exception, a finding when it has no reason, none for another comment.
    """
    rest = comment[1:].lstrip(BLANK)
    if not rest.startswith(EXCEPTION):
        return None
    reason = rest.removeprefix(EXCEPTION).strip(BLANK)
    if not reason:
        return Finding(line=line, rule=Rule.REASONLESS_EXCEPTION)
    return Accepted(line=line, reason=reason)


def step_walk(state: Walk, step: Step, extra: LineRule) -> tuple[Walk, Sequence[Said]]:
    """Walk one line.

    Args:
        state: the walk.
        step: the line.
        extra: the rule of a tarball or a digest, when one applies.

    Returns:
        The walk after it, and what it says.
    """
    parts = parts_of(step.lines[step.index])
    inline = exception_of(parts.comment, step.index + 1)
    seen = Seen(step=step, parts=parts, inline=inline)
    kind = code_line if parts.content else comment_line if parts.comment else blank_line
    return kind(state, seen, extra)


def walk_lines(lines: Sequence[str], extra: LineRule) -> Sequence[Said]:
    """Walk the lines of a workflow or an action.

    Args:
        lines: the lines.
        extra: the rule of a tarball or a digest, when one applies.

    Returns:
        What they say, in order.
    """
    state = START
    said: list[Said] = []
    for index, _ in enumerate(lines):
        state, more = step_walk(state, Step(lines=lines, index=index), extra)
        said.extend(more)
    return [*said, *unused(state.pending)]
