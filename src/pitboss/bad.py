"""The exception of an input the parser cannot classify, and the shape of an object."""

import re
from collections.abc import Mapping

Fields = Mapping[str, object]

# A read gh refused, as the runner says it (pitboss#690): gh's own words with the
# path put after its ``gh:``, so the readers that match ``gh: ... (HTTP n)`` still do.
# The field of a ``Bad`` for a read gh refused: its value is the path and gh's words.
READ = "read"
FAILED = re.compile(r"gh: (?P<path>[^\s/]+/\S+): (?P<said>.*)", re.DOTALL)


def failed(path: str, message: str) -> str:
    """Say a read gh refused, as the parser reads it.

    Args:
        path: the path read.
        message: what ``gh`` said.

    Returns:
        ``gh: <path>: `` and what it said after its own ``gh:``.
    """
    return f"gh: {path}: {message.removeprefix('gh: ')}"


class Bad(Exception):
    """An input the parser cannot classify: its source, field and what it held."""
