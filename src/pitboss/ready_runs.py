"""The failed runs of ``check-ready`` at a head, and what they read.

The keyword is check-ready.

``check-ready`` reads the trusted comments in a form (the plan check, the review),
so a run that started before the newest of them read the PR as it was: its job is
run again by itself. A run that started after it read the PR as it is, and its
failure stands: run again, it would fail again on every sweep. GitHub runs a job
again only once its workflow run (its check suite) is done, so a failed run of a
workflow run still going is neither.
"""

import datetime
from collections.abc import Sequence

from .bad import Fields
from .fields import CHECK_MOMENT, CHECK_TEXT, suite_of, whole
from .handles import Job
from .kinds import Source

OWN = "check-ready"
# A PR bound for the merge queue has every run read as it was: none is after this.
LATEST = datetime.datetime(datetime.MAXYEAR, 12, 31, tzinfo=datetime.UTC)


def settled(runs: Sequence[Fields], reds: Sequence[Fields]) -> Sequence[Fields]:
    """Keep the failed runs whose workflow run is done, which GitHub runs again.

    Args:
        runs: the check runs of the head.
        reds: some failed runs.

    Returns:
        Those of a check suite with no run not completed.
    """
    going = {suite_of(run) for run in runs if CHECK_TEXT(run, "status") != "completed"}
    return [run for run in reds if suite_of(run) not in going]


def rerun(runs: Sequence[Fields], ended: Sequence[Fields]) -> Sequence[Job]:
    """Name the jobs of the runs with no verdict that GitHub runs again now.

    Args:
        runs: the check runs of the head.
        ended: the runs that ended with no verdict on the PR.

    Returns:
        The jobs of those whose workflow run is done.
    """
    return jobs_of(settled(runs, ended))


def jobs_of(runs: Sequence[Fields]) -> Sequence[Job]:
    """Name the jobs of some check runs of Actions, each the job of its number.

    Args:
        runs: the runs.

    Returns:
        Each run's check and job.
    """
    return [
        Job(name=CHECK_TEXT(r, "name"), id=whole(Source.CHECKS, r, "id")) for r in runs
    ]


def failures(runs: Sequence[Fields], reds: Sequence[Fields]) -> Sequence[Fields]:
    """Read the newest run of ``check-ready`` when it failed in a done workflow run.

    Args:
        runs: the check runs of the head.
        reds: the newest run of each failed check.

    Returns:
        That run, or nothing.
    """
    return [run for run in settled(runs, reds) if CHECK_TEXT(run, "name") == OWN]


def started_before(
    own: Sequence[Fields], since: datetime.datetime, before: bool
) -> Sequence[Job]:
    """Name the jobs of failed runs by whether they started before a time.

    A check run of Actions is the job of the same number.

    Args:
        own: the failed runs.
        since: when the newest trusted comment in a form was written.
        before: whether to name the runs that started before it, or the others.

    Returns:
        Their jobs.
    """
    return [
        Job(name=OWN, id=whole(Source.CHECKS, run, "id"))
        for run in own
        if (CHECK_MOMENT(run, "started_at") < since) is before
    ]


def read_until(since: datetime.datetime, bound: bool) -> datetime.datetime:
    """Say until when a failed run of ``check-ready`` read the PR as it was.

    A PR bound for the merge queue (auto-merge on, no queue entry) has every failed
    run read as it was: the queue does not take a PR whose required check is red, so
    only a run of the job again can turn it green (pitboss#660).

    Args:
        since: when the newest trusted comment in a form was written.
        bound: whether the PR is bound for the merge queue.

    Returns:
        The time before which a run started when it read the PR as it was.
    """
    return {True: LATEST, False: since}[bound]


def bound_jobs(own: Sequence[Fields], bound: bool) -> Sequence[Job]:
    """Name the jobs of the failed runs of a PR bound for the merge queue.

    Args:
        own: the failed runs.
        bound: whether the PR is bound for the merge queue.

    Returns:
        Their jobs, none for a PR that is not.
    """
    return {True: jobs_of(own), False: []}[bound]
