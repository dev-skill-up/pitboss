"""What GitHub shows of a write: the one place that reads a read-back answer."""

import json
from collections.abc import Callable, Sequence
from typing import Protocol


class Written(Protocol):
    """What of a write a reader looks for."""

    @property
    def text(self) -> str:
        """The comment or title.

        Returns:
            The text.
        """

    @property
    def body(self) -> str:
        """The text of a ticket.

        Returns:
            The text.
        """


Reader = Callable[[str, Written], int]


def rows(text: str) -> Sequence[object]:
    """Flatten a slurped answer, or take the one object.

    Args:
        text: what ``gh api --paginate --slurp`` printed, or anything else.

    Returns:
        The rows, none for text that is not JSON.
    """
    try:
        found = json.loads(text)
    except ValueError:
        return []
    pages = found if isinstance(found, list) else [found]
    return [r for p in pages for r in (p if isinstance(p, list) else [p])]


def field(text: str, name: str) -> object:
    """Read one field of the first object of an answer.

    Args:
        text: the answer.
        name: the field.

    Returns:
        Its value, ``None`` when the answer has no such object or field.
    """
    first = next(iter(rows(text)), None)
    return first.get(name) if isinstance(first, dict) else None


def count_where(text: str, name: str, value: str) -> int:
    """Count the rows whose field is the value.

    Args:
        text: the answer.
        name: the field.
        value: what it must be, as the caller wrote it.

    Returns:
        How many.
    """
    return sum(
        1
        for r in rows(text)
        if isinstance(r, dict) and str(r.get(name, "")).strip() == value.strip()
    )


def number(text: str, name: str) -> int:
    """Read a whole number field of the first object.

    Args:
        text: the answer.
        name: the field.

    Returns:
        The number, 0 when there is none.
    """
    found = field(text, name)
    return found if isinstance(found, int) and not isinstance(found, bool) else 0


def nested(row: object, outer: str, name: str) -> str:
    """Read a field of an object inside the row.

    Args:
        row: the row.
        outer: the field that holds the object.
        name: the field of that object.

    Returns:
        Its text, empty when it is not shown.
    """
    inside = row.get(outer) if isinstance(row, dict) else None
    found = inside.get(name) if isinstance(inside, dict) else None
    return str(found or "")


def ends(pull: str) -> tuple[str, str]:
    """Read where a PR's head and its base are.

    Args:
        pull: the PR.

    Returns:
        The head sha and the base branch, empty when the PR is not shown.
    """
    first = next(iter(rows(pull)), None)
    return (nested(first, "head", "sha"), nested(first, "base", "ref"))


def merged(text: str, w: Written) -> int:
    """Say whether the PR is shown merged.

    Args:
        text: the PR.
        w: the write.

    Returns:
        1 when it is, else 0.
    """
    return int(field(text, "merged") is True)


def ready(text: str, w: Written) -> int:
    """Say whether the PR is shown ready for review.

    Args:
        text: the PR.
        w: the write.

    Returns:
        1 when it is, else 0.
    """
    return int(field(text, "draft") is False)


def matching(name: str, written: str) -> Reader:
    """Make the reader that counts the rows that say what the write wrote.

    Args:
        name: the field of a row.
        written: the field of the write that the row must hold.

    Returns:
        The reader.
    """

    def reader(text: str, w: Written) -> int:
        return count_where(text, name, getattr(w, written))

    return reader


commented = matching("body", "text")
described = matching("body", "body")
titled = matching("title", "text")


def listed(text: str, w: Written) -> int:
    """Count the rows of a list.

    Args:
        text: the list.
        w: the write.

    Returns:
        How many there are.
    """
    return len(rows(text))


def dispatched(text: str, w: Written) -> int:
    """Read how many dispatched runs are listed.

    Args:
        text: the runs.
        w: the write.

    Returns:
        The count, which a dispatch raises.
    """
    return number(text, "total_count")


def caught_up(compare: str) -> int:
    """Say whether a branch has all of its base.

    Args:
        compare: the comparison of the base with the head.

    Returns:
        1 when the head is behind the base by nothing, else 0.
    """
    return int(field(compare, "behind_by") == 0)


def remote_sha(listing: str) -> str:
    """Read the commit of a branch from ``git ls-remote``.

    Args:
        listing: what it printed.

    Returns:
        The sha, empty when the branch is not there.
    """
    return listing.split()[0] if listing.split() else ""
