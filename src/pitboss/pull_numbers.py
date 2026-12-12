"""The numbers of the open PRs of a list, each with the tickets it says it fixes."""

from . import handles, kinds
from .bad import Bad
from .fields import text_or_empty, whole
from .pulls import refs
from .reading import joined
from .refusal import unparseable


def pull_numbers(text: str, repo: str) -> handles.Listed | kinds.Unparseable:
    """Read a list of PRs into their numbers and the tickets each says it fixes.

    A PR whose own answer cannot be read still holds the tickets its body names
    here, and no other (pitboss#704).

    Args:
        text: the answer.
        repo: ``owner/name``, for a bare ``#N``.

    Returns:
        Each number with the tickets of its body, or ``Unparseable``.
    """
    try:
        return {
            whole(kinds.Source.LIST, x, "number"): refs(
                text_or_empty(kinds.Source.LIST, x, "body"), repo
            )
            for x in joined(kinds.Source.LIST, text)
        }
    except Bad as bad:
        return unparseable(bad, 0)
