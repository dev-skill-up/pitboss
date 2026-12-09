"""The numbers of the open PRs of a list."""

from collections.abc import Sequence

from . import kinds
from .bad import Bad
from .fields import whole
from .reading import joined
from .refusal import unparseable


def pull_numbers(text: str) -> Sequence[int] | kinds.Unparseable:
    """Read a list of PRs into their numbers.

    Args:
        text: the answer.

    Returns:
        The numbers, or ``Unparseable``.
    """
    try:
        return [
            whole(kinds.Source.LIST, x, "number")
            for x in joined(kinds.Source.LIST, text)
        ]
    except Bad as bad:
        return unparseable(bad, 0)
