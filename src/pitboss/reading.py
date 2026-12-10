"""The structural readers of decoded JSON: each says what it found or refuses."""

import json
from collections.abc import Sequence

from collections.abc import Iterable

from . import handles
from .bad import FAILED, READ, Bad, Fields
from .kinds import Source

ENVELOPES = ("check_runs", "workflow_runs", "statuses", "tree", "jobs")


def decode(source: Source, text: str) -> object:
    """Decode JSON text.

    Args:
        source: the input.
        text: its text.

    Returns:
        The value.

    Raises:
        Bad: when it is not JSON; of the field ``READ`` for a read gh refused
            (``bad.failed``), holding the path and gh's words.
    """
    try:
        value: object = json.loads(text)
    except ValueError:
        refused = FAILED.fullmatch(text.strip())
        if refused:
            raise Bad(source, READ, (refused["path"], refused["said"])) from None
        raise Bad(source, "json", text) from None
    return value


def object_of(source: Source, field: str, value: object) -> Fields:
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


def object_at(source: Source, data: Fields, field: str) -> Fields:
    """Read the object a field of an object holds.

    Args:
        source: the input.
        data: the object.
        field: the field.

    Returns:
        The object it holds.
    """
    return object_of(source, field, data.get(field))


def items(source: Source, field: str, value: object) -> Sequence[Fields]:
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


def joined(source: Source, text: str) -> Sequence[Fields]:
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


def items_or_rows(source: Source, answer: object) -> Sequence[Fields]:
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


def one(source: Source, text: str) -> Fields:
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


def refs_at(addresses: Iterable[tuple[str, str]], repo: str) -> Sequence[handles.Ref]:
    """Turn the addresses a text names into tickets.

    Args:
        addresses: each a repository slug (empty for a bare ``#N``) and a number.
        repo: ``owner/name`` for a bare ``#N``.

    Returns:
        Each ticket once, in the order of its address.
    """
    found = {(slug or repo, int(n)) for slug, n in addresses}
    return [handles.ticket_ref(r, n) for r, n in sorted(found)]
