"""The keys of a workflow that ``lint pins`` reads: runners and versions.

``runs-on`` and a matrix's ``os`` may not name a ``-latest`` label, on their line or
as the items of the list they open; ``node-version``, ``java-version`` and
``python-version`` are exact, on their line or as the ``default`` of the input they
open (keyword: lint-pins).
"""

import dataclasses
import enum
from collections.abc import Callable, Mapping

from .pins_kinds import Hit, Rule
from .pins_text import BLANK, KEY, LATEST, Parts, after_dash, is_item, version_ok


class Block(enum.Enum):
    """What a key with no value opened.

    Attributes:
        NONE: nothing.
        RUNNERS: the items of a ``runs-on`` or ``os`` list.
        VERSION: an input whose ``default`` is a version.
    """

    NONE = enum.auto()
    RUNNERS = enum.auto()
    VERSION = enum.auto()


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Opened:
    """The block the lines above opened.

    Attributes:
        block: what it holds.
        indent: the indent of the key that opened it.
    """

    block: Block
    indent: int


CLOSED = Opened(block=Block.NONE, indent=0)
Keyed = tuple[Hit | None, Opened]


def latest(text: str) -> Hit | None:
    """Refuse a text that names a ``-latest`` label.

    Args:
        text: the label or labels.

    Returns:
        The hit, none when no label ends in ``-latest``.
    """
    return (
        None if LATEST.search(text) is None else Hit(rule=Rule.LATEST_RUNNER, span=text)
    )


def inexact(value: str) -> Hit | None:
    """Refuse a version that is not exact.

    Args:
        value: the version.

    Returns:
        The hit, none for an exact version or an expression.
    """
    return None if version_ok(value) else Hit(rule=Rule.INEXACT_VERSION, span=value)


def runners_rule(value: str, indent: int) -> Keyed:
    """Read ``runs-on`` or ``os``.

    Args:
        value: what follows the key.
        indent: the key's indent.

    Returns:
        The hit of its labels, or the list it opens when it has none.
    """
    if not value:
        return None, Opened(block=Block.RUNNERS, indent=indent)
    return latest(value), CLOSED


def version_rule(value: str, indent: int) -> Keyed:
    """Read ``node-version``, ``java-version`` or ``python-version``.

    Args:
        value: what follows the key.
        indent: the key's indent.

    Returns:
        The hit of its version, or the input it opens when it has none.
    """
    if not value:
        return None, Opened(block=Block.VERSION, indent=indent)
    return inexact(value), CLOSED


def other_rule(value: str, indent: int) -> Keyed:
    """Read any other key.

    Args:
        value: unused.
        indent: unused.

    Returns:
        Nothing, and no block.
    """
    return None, CLOSED


KEY_RULES: Mapping[str, Callable[[str, int], Keyed]] = {
    "runs-on": runners_rule,
    "os": runners_rule,
    "node-version": version_rule,
    "java-version": version_rule,
    "python-version": version_rule,
}


def key_value(content: str) -> tuple[str, str] | None:
    """Read the key of a content, after a list item's dash.

    Args:
        content: the content.

    Returns:
        The key and its value, none when the content starts with no key.
    """
    text = after_dash(content)
    keyed = KEY.match(text)
    if keyed is None:
        return None
    end = keyed.end()
    return keyed.group(1), text[end:].lstrip(BLANK)


def default_rule(parts: Parts, opened: Opened) -> Keyed:
    """Read a line inside an input that holds a version.

    Args:
        parts: the line.
        opened: the input.

    Returns:
        The hit of its ``default``, or the input still open for another key.
    """
    keyed = key_value(parts.content)
    if keyed is None or keyed[0] != "default":
        return None, opened
    return inexact(keyed[1]), CLOSED


def key_rule(parts: Parts, opened: Opened) -> Keyed:
    """Read a line as a runner label or a version.

    Args:
        parts: the line.
        opened: the block the lines above opened.

    Returns:
        The hit, and the block open after the line.
    """
    if opened.block is Block.RUNNERS and is_item(parts.content):
        return latest(parts.content), opened
    if opened.block is Block.VERSION and parts.indent > opened.indent:
        return default_rule(parts, opened)
    keyed = key_value(parts.content)
    if keyed is None:
        return None, CLOSED
    return KEY_RULES.get(keyed[0], other_rule)(keyed[1], parts.indent)
