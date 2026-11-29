"""The exception of an input the parser cannot classify, and the shape of an object."""

from collections.abc import Mapping

Fields = Mapping[str, object]


class Bad(Exception):
    """An input the parser cannot classify: its source, field and what it held."""
