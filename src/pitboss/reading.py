"""The readers of decoded JSON: each says what it found or refuses."""

import json
from collections.abc import Mapping, Sequence, Set

from . import states as s

Fields = Mapping[str, object]


ENVELOPES = ("check_runs", "workflow_runs")


class Bad(Exception):
    """An input the parser cannot classify: its source, field and what it held."""


def unparseable(bad: Exception, number: int) -> s.Unparseable:
    """Say an exception as the state.

    Args:
        bad: the exception.
        number: the PR or ticket asked for.

    Returns:
        The ``Unparseable`` that names its input and field.
    """
    source, field, value = bad.args
    return s.Unparseable(
        number=number, source=source, field=field, value=repr(value)[:80]
    )


def decode(source: s.Source, text: str) -> object:
    """Decode JSON text.

    Args:
        source: the input.
        text: its text.

    Returns:
        The value.

    Raises:
        Bad: when it is not JSON.
    """
    try:
        value: object = json.loads(text)
    except ValueError:
        raise Bad(source, "json", text) from None
    return value


def object_of(source: s.Source, field: str, value: object) -> Fields:
    """Read an object.

    Args:
        source: the input.
        field: the field it is the value of.
        value: the value.

    Returns:
        The object.

    Raises:
        Bad: when it is none.
    """
    if not isinstance(value, dict):
        raise Bad(source, field, value)
    return value


def items(source: s.Source, field: str, value: object) -> Sequence[Fields]:
    """Read a list of objects.

    Args:
        source: the input.
        field: the field it is the value of.
        value: the value.

    Returns:
        The objects.

    Raises:
        Bad: when it is not a list of objects.
    """
    if not isinstance(value, list):
        raise Bad(source, field, value)
    return [object_of(source, field, x) for x in value]


def joined(source: s.Source, text: str) -> Sequence[Fields]:
    """Join the pages of an answer.

    Args:
        source: the input.
        text: the output of ``gh api --paginate --slurp``.

    Returns:
        The objects of every page; an envelope's list is unwrapped.
    """
    out: list[Fields] = []
    for each in items_or_rows(source, decode(source, text)):
        wrapped = [k for k in ENVELOPES if k in each]
        out.extend(items(source, wrapped[0], each[wrapped[0]]) if wrapped else [each])
    return out


def items_or_rows(source: s.Source, answer: object) -> Sequence[Fields]:
    """Read the pages as objects, a page that is a list being its own objects.

    Args:
        source: the input.
        answer: the decoded output.

    Returns:
        One object for each page, or each object of a page that is a list.

    Raises:
        Bad: when the answer is not a list.
    """
    if not isinstance(answer, list):
        raise Bad(source, "pages", answer)
    out: list[Fields] = []
    for each in answer:
        out.extend(
            items(source, "page", each)
            if isinstance(each, list)
            else [object_of(source, "page", each)]
        )
    return out


def one(source: s.Source, text: str) -> Fields:
    """Read an answer that is one object.

    Args:
        source: the input.
        text: the output of ``gh api --paginate --slurp``.

    Returns:
        The object.

    Raises:
        Bad: when the answer is not exactly one object.
    """
    found = joined(source, text)
    if len(found) != 1:
        raise Bad(source, "object", text)
    return found[0]


def text_of(source: s.Source, data: Mapping[str, object], field: str) -> str:
    """Read a string field.

    Args:
        source: the input.
        data: the object.
        field: the field.

    Returns:
        The string.

    Raises:
        Bad: when it is not one.
    """
    value = data.get(field)
    if not isinstance(value, str):
        raise Bad(source, field, value)
    return value


def text_or_empty(source: s.Source, data: Mapping[str, object], field: str) -> str:
    """Read a string field that GitHub leaves null when empty.

    Args:
        source: the input.
        data: the object.
        field: the field.

    Returns:
        The string, empty for null.
    """
    return "" if data.get(field) is None else text_of(source, data, field)


def whole(source: s.Source, data: Mapping[str, object], field: str) -> int:
    """Read a whole number field.

    Args:
        source: the input.
        data: the object.
        field: the field.

    Returns:
        The number.

    Raises:
        Bad: when it is not one.
    """
    value = data.get(field)
    if not isinstance(value, int) or isinstance(value, bool):
        raise Bad(source, field, value)
    return value


def truth(source: s.Source, data: Mapping[str, object], field: str) -> bool:
    """Read a true or false field.

    Args:
        source: the input.
        data: the object.
        field: the field.

    Returns:
        The value.

    Raises:
        Bad: when it is not one.
    """
    value = data.get(field)
    if not isinstance(value, bool):
        raise Bad(source, field, value)
    return value


def one_of(source: s.Source, field: str, value: str, known: Set[str]) -> str:
    """Take a value that must be one of a known set.

    Args:
        source: the input.
        field: the field.
        value: the value.
        known: the values it may be.

    Returns:
        The value.

    Raises:
        Bad: when it is not known.
    """
    if value not in known:
        raise Bad(source, field, value)
    return value
