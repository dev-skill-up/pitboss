"""The parser of ``recheck-ready``: the newest run of a job of a head, and its run.

GitHub reruns a job only once its workflow run is done; a check run of Actions is
the job of the same number, and the runs of one workflow run share a check suite.
"""

from collections.abc import Sequence

from . import kinds
from . import recheck_states as rs
from .bad import Bad, Fields
from .fields import CHECK_TEXT, current, newest_by_id, one_of, suite_of, whole
from .lights import GREEN, PENDING
from .reading import joined
from .refusal import unparseable

CHECKS = kinds.Source.CHECKS
PASSED = GREEN - {"skipped"}


def number_of(row: Fields) -> int:
    """Read the number of a check run or a check suite.

    Args:
        row: the run or the suite.

    Returns:
        Its ``id``.
    """
    return whole(CHECKS, row, "id")


def done(check: Fields) -> bool:
    """Say whether a check run is done.

    Args:
        check: the check run.

    Returns:
        Whether its status is ``completed``.
    """
    status = CHECK_TEXT(check, "status")
    return one_of(kinds.Source.CHECKS, "status", status, PENDING | {"completed"}) == (
        "completed"
    )


def found(runs: Sequence[Fields], job: str) -> rs.Recheck:
    """Name the state of the newest run of a job among a head's check runs.

    Args:
        runs: the check runs.
        job: the job's name.

    Returns:
        The state.
    """
    mine = [
        c
        for c in newest_by_id(kinds.Source.CHECKS, current(runs), "name")
        if CHECK_TEXT(c, "name") == job
    ]
    if not mine:
        return rs.RecheckMissing(job=job)
    newest = mine[0]
    number = number_of(newest)
    suite = suite_of(newest)
    busy = [c for c in runs if suite_of(c) == suite and not done(c)]
    if busy:
        return rs.RecheckRunning(job=job, id=number)
    conclusion = CHECK_TEXT(newest, "conclusion")
    if conclusion == "skipped":
        return rs.RecheckSkipped(job=job, id=number)
    if conclusion in PASSED:
        return rs.RecheckPassed(job=job, id=number)
    return rs.RecheckFinished(job=job, id=number)


def recheck(checks: str, job: str, wanted: int) -> rs.Recheck | kinds.Unparseable:
    """Read a head's check runs into the state of a job.

    Args:
        checks: the check runs of the head.
        job: the job's name.
        wanted: the PR, said in an ``Unparseable``.

    Returns:
        The state, or ``Unparseable``.
    """
    try:
        return found(joined(kinds.Source.CHECKS, checks), job)
    except Bad as bad:
        return unparseable(bad, wanted)
