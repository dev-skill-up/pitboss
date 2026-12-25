"""The typed readers of one field of a decoded object."""

import datetime
import re
import functools
from collections.abc import Mapping, Sequence, Set

from .bad import Bad, Fields
from .kinds import Source


def text_of(source: Source, data: Mapping[str, object], field: str) -> str:
    """Read a string field.

    Args:
        source: the input.
        data: the object.
        field: the field.

    Returns:
        The string.

    Raises:
        Bad: when it is not one.
    """
    value = data.get(field)
    if not isinstance(value, str):
        raise Bad(source, field, value)
    return value


def text_or_empty(source: Source, data: Mapping[str, object], field: str) -> str:
    """Read a string field that GitHub leaves null when empty.

    Args:
        source: the input.
        data: the object.
        field: the field.

    Returns:
        The string, empty for null.
    """
    return "" if data.get(field) is None else text_of(source, data, field)


def whole(source: Source, data: Mapping[str, object], field: str) -> int:
    """Read a whole number field.

    Args:
        source: the input.
        data: the object.
        field: the field.

    Returns:
        The number.

    Raises:
        Bad: when it is not one.
    """
    value = data.get(field)
    if not isinstance(value, int) or isinstance(value, bool):
        raise Bad(source, field, value)
    return value


def truth(source: Source, data: Mapping[str, object], field: str) -> bool:
    """Read a true or false field.

    Args:
        source: the input.
        data: the object.
        field: the field.

    Returns:
        The value.

    Raises:
        Bad: when it is not one.
    """
    value = data.get(field)
    if not isinstance(value, bool):
        raise Bad(source, field, value)
    return value


def one_of(source: Source, field: str, value: str, known: Set[str]) -> str:
    """Take a value that must be one of a known set.

    Args:
        source: the input.
        field: the field.
        value: the value.
        known: the values it may be.

    Returns:
        The value.

    Raises:
        Bad: when it is not known.
    """
    if value not in known:
        raise Bad(source, field, value)
    return value


def moment(source: Source, data: Mapping[str, object], field: str) -> datetime.datetime:
    """Read a time field that GitHub writes as ISO 8601 with a zone.

    Args:
        source: the input.
        data: the object.
        field: the field.

    Returns:
        The time.

    Raises:
        Bad: when it is not one.
    """
    value = text_of(source, data, field)
    try:
        said = datetime.datetime.fromisoformat(value)
    except ValueError:
        raise Bad(source, field, value) from None
    if said.tzinfo is None:
        raise Bad(source, field, value)
    return said


CHECK_TEXT = functools.partial(text_of, Source.CHECKS)
CHECK_TEXT_OR_EMPTY = functools.partial(text_or_empty, Source.CHECKS)
CHECK_MOMENT = functools.partial(moment, Source.CHECKS)
STATUS_TEXT = functools.partial(text_of, Source.STATUSES)
PULL_TEXT = functools.partial(text_of, Source.PULL)
RUN_TEXT = functools.partial(text_of, Source.RUNS)
COMMENT_TEXT = functools.partial(text_of, Source.COMMENTS)
COMMENT_TEXT_OR_EMPTY = functools.partial(text_or_empty, Source.COMMENTS)
# The workflow run and the job a check run of Actions is of (keyword: moved-input).
JOB = re.compile(r"/actions/runs/(\d+)/job/(\d+)")


def newest_by_id(
    source: Source, found: Sequence[Fields], name: str
) -> Sequence[Fields]:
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


def suite_of(check: Fields) -> int:
    """Read the check suite a check run is of.

    Args:
        check: the check run.

    Returns:
        The suite's number.

    Raises:
        Bad: when it names no suite.
    """
    suite = check.get("check_suite")
    if not isinstance(suite, dict):
        raise Bad(Source.CHECKS, "check_suite", suite)
    return whole(Source.CHECKS, suite, "id")


def current(found: Sequence[Fields]) -> Sequence[Fields]:
    """Drop the check runs of each workflow run that a newer one replaced.

    The jobs of one workflow run share a check suite (keyword: superseded-runs),
    so a failed or cancelled job of a replaced run says nothing of the head. A
    check run does not name its workflow. A name is one check (as
    ``newest_by_id`` reads it), so a newer suite that holds a check of the same
    name is taken as a newer run of the same workflow, and every row of the older
    suite is dropped: a job the newer run has not reached yet is absent, not
    failed. Its one limit: two workflows that share a plain job name read as one,
    so the older suite's other rows read as absent; mapping each suite to its
    ``workflow_id`` through ``actions/runs?head_sha=`` would tell them apart.

    Args:
        found: the check runs of a head.

    Returns:
        The check runs of the suites no newer suite replaced.
    """
    names: dict[int, set[str]] = {}
    for row in found:
        names.setdefault(suite_of(row), set()).add(CHECK_TEXT(row, "name"))
    replaced = {
        older
        for older, held in names.items()
        for newer, holds in names.items()
        if newer > older and held & holds
    }
    return [row for row in found if suite_of(row) not in replaced]


def numbers_of(row: Fields) -> tuple[int, int]:
    """Read the workflow run and the job a check run is of.

    Args:
        row: a check run.

    Returns:
        The run's number and the job's, 0 and 0 when it is not a job of Actions.
    """
    found = JOB.search(CHECK_TEXT_OR_EMPTY(row, "details_url"))
    return (int(found.group(1)), int(found.group(2))) if found else (0, 0)


def job_of(row: Fields) -> int:
    """Read the job a check run is of.

    Args:
        row: a check run.

    Returns:
        The job's number, 0 when the run is not a job of Actions.
    """
    return numbers_of(row)[1]


def touches(files: Sequence[str], prefix: str) -> bool:
    """Say whether a PR changes a file under a directory.

    Args:
        files: the files it changes.
        prefix: the directory, with its slash.

    Returns:
        Whether one of them is under it.
    """
    return any(name.startswith(prefix) for name in files)
