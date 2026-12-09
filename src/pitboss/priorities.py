"""The priority a ticket carries as a label."""

from collections.abc import Mapping

from .bad import Bad
from .fields import text_of
from .kinds import Source
from .reading import items
from .ticketed import LABELS, Priority

PRIORITIES = {label: p for p, label in LABELS.items()}


def priority_of(data: Mapping[str, object]) -> Priority | None:
    """Read the priority label of a ticket.

    Args:
        data: the issue.

    Returns:
        The one priority label it carries, none when it carries none.

    Raises:
        Bad: when it carries more than one.
    """
    named = {
        text_of(Source.ISSUE, row, "name")
        for row in items(Source.ISSUE, "labels", data.get("labels"))
    }
    found = sorted(named & PRIORITIES.keys())
    if len(found) > 1:
        raise Bad(Source.ISSUE, "labels", ",".join(sorted(named)))
    return PRIORITIES[found[0]] if found else None
