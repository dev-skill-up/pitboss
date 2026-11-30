"""The repositories of an owner that are not archived, as the parser reads them."""

from collections.abc import Sequence

from . import kinds
from .bad import Bad
from .fields import text_of, truth
from .reading import joined
from .refusal import unparseable

Names = Sequence[str] | kinds.Unparseable


def live(text: str) -> Names:
    """Read a list of repositories into the names of those not archived.

    Args:
        text: the answer.

    Returns:
        Their ``owner/name``, or ``Unparseable``.
    """
    try:
        rows = joined(kinds.Source.REPOS, text)
        return [
            text_of(kinds.Source.REPOS, x, "full_name")
            for x in rows
            if not truth(kinds.Source.REPOS, x, "archived")
        ]
    except Bad as bad:
        return unparseable(bad, 0)
