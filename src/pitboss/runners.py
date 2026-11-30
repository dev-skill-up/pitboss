"""The edge's reading of the runners of a repository (keyword: runner-pressure).

GitHub says what waits for a runner in the workflow runs of the repository: a run
of a merge queue (``merge_group``) with a queued job is a queue, and queued runs of
other events with none in progress are a backlog. Both are read here into one state.
"""

import dataclasses
import datetime
from collections.abc import Callable, Mapping, Sequence

from . import pressure_states as ps
from .bad import Bad, Fields
from .fields import moment, text_of, whole
from .kinds import Source
from .reading import joined
from .refusal import unparseable
from .runner import Runner, get

MERGE_GROUP = "merge_group"
PAGE = "per_page=100"
SOURCE = Source.RUNNERS


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Texts:
    """What was read of the runs of one repository, as the text of each answer.

    Attributes:
        queued: the runs that wait for a runner.
        running: the runs in progress.
        jobs: the jobs of each merge queue run, one answer for each.
    """

    queued: str
    running: str
    jobs: Sequence[str] = ()


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Counts:
    """What the runs add up to.

    Attributes:
        jobs: the queued jobs of merge queue runs.
        runs: the queued runs of other events.
        running: the runs in progress.
        oldest_age: how long the oldest queued run of another event has waited.
    """

    jobs: int
    runs: int
    running: int
    oldest_age: datetime.timedelta


def merge_group_ids(texts: Sequence[str]) -> Sequence[int]:
    """Read the merge queue runs of some answers.

    Args:
        texts: answers of runs.

    Returns:
        The id of each run whose event is ``merge_group``.
    """
    rows = [r for t in texts for r in joined(SOURCE, t)]
    return [
        whole(SOURCE, r, "id")
        for r in rows
        if text_of(SOURCE, r, "event") == MERGE_GROUP
    ]


def waiting_jobs(text: str) -> int:
    """Count the jobs of a run that wait for a runner.

    Args:
        text: the answer of a run's jobs.

    Returns:
        How many are queued.
    """
    return sum(text_of(SOURCE, j, "status") == "queued" for j in joined(SOURCE, text))


def others_of(text: str) -> Sequence[Fields]:
    """Read the queued runs that are not of a merge queue.

    Args:
        text: the answer of the queued runs.

    Returns:
        Those runs.
    """
    return [
        r for r in joined(SOURCE, text) if text_of(SOURCE, r, "event") != MERGE_GROUP
    ]


def counted(texts: Texts, now: datetime.datetime) -> Counts:
    """Add the runs up.

    Args:
        texts: what was read.
        now: the time.

    Returns:
        The counts.
    """
    others = others_of(texts.queued)
    ages = [now - moment(SOURCE, r, "created_at") for r in others]
    return Counts(
        jobs=sum(waiting_jobs(t) for t in texts.jobs),
        runs=len(others),
        running=len(joined(SOURCE, texts.running)),
        oldest_age=max(ages, default=datetime.timedelta(0)),
    )


def as_queue(c: Counts) -> ps.Pressure:
    """Name the state of a merge queue with jobs waiting.

    Args:
        c: the counts.

    Returns:
        ``Queue``.
    """
    return ps.Queue(jobs=c.jobs)


def as_backlog(c: Counts) -> ps.Pressure:
    """Name the state of queued runs with no run in progress.

    Args:
        c: the counts.

    Returns:
        ``Backlog``.
    """
    return ps.Backlog(runs=c.runs, running=c.running, oldest_age=c.oldest_age)


def as_clear(c: Counts) -> ps.Pressure:
    """Name the state of runners nothing waits for.

    Args:
        c: the counts.

    Returns:
        ``Clear``.
    """
    return ps.Clear()


NAMED: Mapping[tuple[bool, bool], Callable[[Counts], ps.Pressure]] = {
    (True, True): as_queue,
    (True, False): as_queue,
    (False, True): as_backlog,
    (False, False): as_clear,
}


def named(texts: Texts, now: datetime.datetime) -> ps.Pressure:
    """Name the state of the runners of a repository from what was read.

    A merge queue with a queued job is ``Queue`` whatever else waits; queued runs of
    other events with none in progress are ``Backlog``; anything else is ``Clear``.

    Args:
        texts: what was read.
        now: the time.

    Returns:
        The state, or ``Unparseable`` when an answer is not runs.
    """
    try:
        c = counted(texts, now)
    except Bad as bad:
        return unparseable(bad, 0)
    return NAMED[(c.jobs > 0, c.runs > 0 and c.running == 0)](c)


def read(run: Runner, repo: str, now: datetime.datetime) -> ps.Pressure:
    """Read the runners of a repository into their state.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        now: the time.

    Returns:
        The state.
    """
    base = f"repos/{repo}/actions/runs"
    queued = get(run, f"{base}?status=queued&{PAGE}")
    running = get(run, f"{base}?status=in_progress&{PAGE}")
    try:
        ids = merge_group_ids([queued, running])
    except Bad as bad:
        return unparseable(bad, 0)
    jobs = [get(run, f"{base}/{i}/jobs?{PAGE}") for i in ids]
    return named(Texts(queued=queued, running=running, jobs=jobs), now)


def told(run: Runner, repo: str, now: datetime.datetime) -> ps.Pressure:
    """Take the caller's word that the runners are under pressure.

    Args:
        run: unused.
        repo: unused.
        now: unused.

    Returns:
        ``Told``.
    """
    return ps.Told()
