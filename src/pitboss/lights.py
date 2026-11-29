"""The lights of a head: the newest run of each check, and each commit status."""

import enum
from collections.abc import Mapping, Sequence

from . import states as s
from .bad import Fields
from .fields import one_of, text_of, whole
from .reading import joined

STATUS_LIGHTS = {
    "success": "GREEN",
    "pending": "PENDING",
    "failure": "RED",
    "error": "RED",
}
GREEN = {"success", "neutral", "skipped"}
PENDING = {"queued", "in_progress", "waiting", "pending", "requested"}
RED = {
    "failure",
    "cancelled",
    "timed_out",
    "action_required",
    "stale",
    "startup_failure",
}


class Light(enum.Enum):
    """What a check run says.

    Attributes:
        GREEN: passed.
        RED: failed.
        PENDING: not finished.
    """

    GREEN = enum.auto()
    RED = enum.auto()
    PENDING = enum.auto()


def check_light(check: Mapping[str, object]) -> Light:
    """Say what a check run says.

    Args:
        check: a check run.

    Returns:
        Its light.
    """
    status = one_of(
        s.Source.CHECKS,
        "status",
        text_of(s.Source.CHECKS, check, "status"),  # noqa: SLD801
        PENDING | {"completed"},
    )
    if status != "completed":
        return Light.PENDING
    said = text_of(s.Source.CHECKS, check, "conclusion")  # noqa: SLD801
    one_of(s.Source.CHECKS, "conclusion", said, GREEN | RED)
    return Light.GREEN if said in GREEN else Light.RED


def newest(source: s.Source, found: Sequence[Fields], name: str) -> Sequence[Fields]:
    """Keep the newest row of each name, by its id.

    Args:
        source: the input.
        found: check runs or statuses.
        name: the field that names a check.

    Returns:
        One row for each name: the one with the highest id.
    """
    best: dict[str, Fields] = {}
    for row in found:
        each = text_of(source, row, name)
        if each not in best or whole(source, row, "id") > whole(
            source, best[each], "id"
        ):
            best[each] = row
    return list(best.values())


def status_light(row: Fields) -> Light:
    """Say what a commit status says.

    Args:
        row: a commit status.

    Returns:
        Its light.
    """
    said = one_of(
        s.Source.STATUSES,
        "state",
        text_of(s.Source.STATUSES, row, "state"),  # noqa: SLD801
        set(STATUS_LIGHTS),
    )
    return Light[STATUS_LIGHTS[said]]


def lights_of(checks: str, statuses: str) -> Sequence[tuple[str, Light]]:
    """Read each check of a head: the newest run of each name, and each status.

    Args:
        checks: the check runs.
        statuses: the commit statuses.

    Returns:
        Each check's name and what it says.
    """
    runs = newest(s.Source.CHECKS, joined(s.Source.CHECKS, checks), "name")
    states = newest(s.Source.STATUSES, joined(s.Source.STATUSES, statuses), "context")
    return [
        *[
            (text_of(s.Source.CHECKS, c, "name"), check_light(c))  # noqa: SLD801
            for c in runs  # noqa: SLD801
        ],  # noqa: SLD801
        *[
            (text_of(s.Source.STATUSES, c, "context"), status_light(c))  # noqa: SLD801
            for c in states  # noqa: SLD801
        ],  # noqa: SLD801
    ]
