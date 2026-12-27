"""The typed readers of one field of a decoded object."""

import datetime
import functools
from collections.abc import Callable, Mapping, Sequence, Set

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


# The field that names a row, and the rows read: of the runs, those not replaced.
NEWEST: Mapping[Source, tuple[str, Callable[[Sequence[Fields]], Sequence[Fields]]]] = {
    Source.CHECKS: ("name", current),
    Source.STATUSES: ("context", list),
}


def newest_of(source: Source, found: Sequence[Fields]) -> Sequence[Fields]:
    """Keep the newest row of each check, or of each status, of a head.

    Args:
        source: the check runs or the commit statuses.
        found: the rows.

    Returns:
        One row for each name; a check's is of the newest workflow run holding it.
    """
    name, kept = NEWEST[source]
    return newest_by_id(source, kept(found), name)


def unrun_of(newest: Sequence[Fields]) -> Set[str]:
    """Name the checks whose newest workflow run ran no job (keyword: unrun).

    A workflow that runs no job for a draft leaves every job of its run skipped, and
    GitHub counts a skipped required check as passed, so a PR just marked ready reads
    as green until its new run is there (pitboss#749). A check skipped on purpose
    shares its check suite with the job that decided the skip. No time is compared:
    a draft's run may skip its jobs after the PR was marked ready. Its one limit: a
    run that skips every job of a ready PR reads as not run.

    Args:
        newest: the newest run of each check, of the suites no newer one replaced.

    Returns:
        The names of those in a suite where every one is skipped.
    """
    skipped = [CHECK_TEXT_OR_EMPTY(row, "conclusion") == "skipped" for row in newest]
    ran = {suite_of(row) for row, off in zip(newest, skipped, strict=True) if not off}
    return {CHECK_TEXT(row, "name") for row in newest if suite_of(row) not in ran}
