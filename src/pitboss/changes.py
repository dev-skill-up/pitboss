"""The files a PR changes, as GitHub's answer of its files says them."""

from collections.abc import Sequence

from . import kinds
from .bad import Fields
from .fields import text_of, whole
from .markup import SUFFIXES
from .reading import joined


def changes_of(text: str) -> Sequence[tuple[str, Fields]]:
    """Read each file a PR changes.

    Args:
        text: the answer.

    Returns:
        Each file's name and what the answer says of it.
    """
    return [
        (text_of(kinds.Source.FILES, f, "filename"), f)
        for f in joined(kinds.Source.FILES, text)
    ]


def files_of(text: str) -> Sequence[str]:
    """Read the files a PR changes.

    Args:
        text: the answer.

    Returns:
        Their names.
    """
    return [name for name, _ in changes_of(text)]


def added_of(text: str) -> Sequence[tuple[str, int]]:
    """Read the .md and .rst files a PR adds lines to (keyword: markup-lines).

    Args:
        text: the answer.

    Returns:
        Each such file, in any case, and the number of lines it gets, in the
        answer's order; a file that only loses lines is not one.
    """
    counted = [
        (name, whole(kinds.Source.FILES, f, "additions"))
        for name, f in changes_of(text)
        if name.lower().endswith(SUFFIXES)
    ]
    return [(name, added) for name, added in counted if added]
