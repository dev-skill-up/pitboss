"""The lights of a head: the newest run of each check, and each commit status."""

import datetime
import enum
from collections.abc import Mapping, Sequence

from . import states as s
from .bad import Fields
from .fields import moment, one_of, text_of, text_or_empty, whole
from .reading import joined

STATUS_LIGHTS = {
    "success": "GREEN",
    "pending": "PENDING",
    "failure": "RED",
    "error": "RED",
}
GREEN = {"success", "neutral", "skipped"}
PENDING = {"queued", "in_progress", "waiting", "pending", "requested"}
E2E_PREFIX = "e2e ("
RERUN_BY_COMMENT = {"guidelines-lint"}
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
        OUTDATED: failed before the newest finished check, and a comment reruns it.
    """

    GREEN = enum.auto()
    RED = enum.auto()
    PENDING = enum.auto()
    OUTDATED = enum.auto()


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


def finished(runs: Sequence[Fields]) -> datetime.datetime | None:
    """Say when the newest check run finished.

    Args:
        runs: the newest run of each check.

    Returns:
        The latest completion time, none when no run has finished.
    """
    done = [
        moment(s.Source.CHECKS, c, "completed_at")  # noqa: SLD801
        for c in runs
        if text_or_empty(s.Source.CHECKS, c, "completed_at")  # noqa: SLD801
    ]
    return max(done, default=None)


def status_state(row: Fields, last: datetime.datetime | None) -> Light:
    """Say what a commit status says, and whether a comment would change it.

    Args:
        row: a commit status.
        last: when the newest check run finished.

    Returns:
        Its light; ``OUTDATED`` when it is red, listens for a comment, and is older
        than ``last``.
    """
    light = status_light(row)
    name = text_of(s.Source.STATUSES, row, "context")  # noqa: SLD801
    if last is None or light is not Light.RED or name not in RERUN_BY_COMMENT:
        return light
    return (
        Light.OUTDATED if moment(s.Source.STATUSES, row, "updated_at") < last else light
    )


def lights_of(checks: str, statuses: str) -> Sequence[tuple[str, Light]]:
    """Read each check of a head: the newest run of each name, and each status.

    Args:
        checks: the check runs.
        statuses: the commit statuses.

    Returns:
        Each check's name and what it says.
    """
    runs = newest(  # noqa: SLD801
        s.Source.CHECKS, joined(s.Source.CHECKS, checks), "name"
    )  # noqa: SLD801
    states = newest(s.Source.STATUSES, joined(s.Source.STATUSES, statuses), "context")
    last = finished(runs)
    return [
        *[
            (named_by(s.Source.CHECKS, c, "name"), check_light(c))  # noqa: SLD801
            for c in runs  # noqa: SLD801
        ],  # noqa: SLD801
        *[
            (named_by(s.Source.STATUSES, c, "context"), status_state(c, last))
            for c in states
        ],
    ]


def named_by(source: s.Source, row: Fields, field: str) -> str:
    """Read the name of a check run or a status.

    Args:
        source: the input.
        row: the row.
        field: ``name`` or ``context``.

    Returns:
        The name.
    """
    return text_of(source, row, field)


def e2e_succeeded(checks: str) -> bool:
    """Say whether an e2e group succeeded at the head, whenever it ran.

    Args:
        checks: the check runs of the head.

    Returns:
        Whether the newest run of some ``e2e (<group>)`` ended in success.
    """
    runs = newest(  # noqa: SLD801
        s.Source.CHECKS, joined(s.Source.CHECKS, checks), "name"
    )  # noqa: SLD801
    return any(
        named_by(s.Source.CHECKS, c, "name").startswith(E2E_PREFIX)  # noqa: SLD801
        and text_or_empty(s.Source.CHECKS, c, "conclusion") == "success"  # noqa: SLD801
        for c in runs
    )
