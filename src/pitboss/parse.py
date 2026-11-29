"""The parser: the only code that reads GitHub data.

It returns one state, or Unparseable. Anything it cannot map to a known value is
an ``Unparseable`` that names the input and the field. No I/O.
"""

from collections.abc import Sequence

from . import states as s
from .classify import named
from .refusal import unparseable
from .bad import Bad
from .fields import whole
from .reading import joined
from .pulls import head_of as head_of  # noqa: F401
from .pulls import refs_of as refs_of  # noqa: F401
from .seen import Gates as Gates
from .seen import Texts as Texts
from .seen import look


def pull(
    texts: Texts, repo: str, wanted: int, gates: Gates = Gates()
) -> s.PullState | s.Unparseable:
    """Read a PR into its state.

    Args:
        texts: what was read.
        repo: ``owner/name``.
        wanted: the number asked for, said in an ``Unparseable``.
        gates: holds and pressure.

    Returns:
        Its one state, or ``Unparseable``.
    """
    try:
        return named(look(texts, repo, gates))
    except Bad as bad:
        return unparseable(bad, wanted)


def open_numbers(text: str) -> Sequence[int] | s.Unparseable:
    """Read a list of PRs into their numbers.

    Args:
        text: the answer.

    Returns:
        The numbers, or ``Unparseable``.
    """
    try:
        return [whole(s.Source.LIST, x, "number") for x in joined(s.Source.LIST, text)]
    except Bad as bad:
        return unparseable(bad, 0)
