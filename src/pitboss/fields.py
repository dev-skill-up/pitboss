"""The typed readers of one field of a decoded object."""

from collections.abc import Mapping, Set

from . import states as s
from .reading import Bad, Fields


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
