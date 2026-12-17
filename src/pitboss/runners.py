"""The edge's reading of the runners of a repository (keyword: runner-pressure).

GitHub says what waits for a runner in the workflow runs of the repository: a run
of a merge queue (``merge_group``) with a queued job is a queue, and queued runs of
other events with none in progress are a backlog. Both are read here into one state.

A queued run that GitHub never started is no item of a backlog (keyword:
never-started): ``unstarted`` reads each queued run into its state.
"""

import dataclasses
import datetime
from collections.abc import Callable, Mapping, Sequence

from . import pressure_states as ps
from . import unstarted
from .bad import Bad, Fields
from .fields import text_of, whole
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
        finished: the completed runs of each head of an old queued run, by head.
        started: the jobs of each queued run that may never have started, by id.
    """

    queued: str
    running: str
    jobs: Sequence[str] = ()
    finished: Mapping[str, str] = dataclasses.field(default_factory=dict)
    started: Mapping[int, str] = dataclasses.field(default_factory=dict)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Counts:
    """What the runs add up to.

    Attributes:
        jobs: the queued jobs of merge queue runs.
        runs: the queued runs of other events that wait for a runner.
        running: the runs in progress, and the queued runs with a job in progress.
        oldest_age: how long the oldest of those has waited.
    """

    jobs: int
    runs: int
    running: int
    oldest_age: datetime.timedelta


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Reading:
    """The state of the runners, and the queued runs GitHub never started.

    Attributes:
        pressure: the state of the runners.
        never_started: the runs, each its own state.
    """

    pressure: ps.Pressure | None
    never_started: Sequence[unstarted.NeverStarted] = ()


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


def counted(waiting: Sequence[unstarted.Waiting], busy: int, texts: Texts) -> Counts:
    """Add the runs up.

    Args:
        waiting: the queued runs of other events that wait for a runner.
        busy: the queued runs with a job in progress (keyword: taken).
        texts: what was read.

    Returns:
        The counts.
    """
    return Counts(
        jobs=sum(waiting_jobs(t) for t in texts.jobs),
        runs=len(waiting),
        running=len(joined(SOURCE, texts.running)) + busy,
        oldest_age=max((w.age for w in waiting), default=datetime.timedelta(0)),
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


def as_clear(c: Counts) -> None:
    """Name the state of runners nothing waits for.

    Args:
        c: the counts.

    Returns:
        None: nothing waits.
    """
    return None


NAMED: Mapping[tuple[bool, bool], Callable[[Counts], ps.Pressure | None]] = {
    (True, True): as_queue,
    (True, False): as_queue,
    (False, True): as_backlog,
    (False, False): as_clear,
}


def named(texts: Texts, now: datetime.datetime) -> Reading:
    """Name the state of the runners of a repository from what was read.

    A merge queue with a queued job is ``Queue`` whatever else waits; queued runs of
    other events that wait for a runner, with none in progress, are ``Backlog``;
    anything else is none. A run GitHub never started is none of them; a queued run
    with a job in progress counts as a run in progress (keyword: taken).

    Args:
        texts: what was read.
        now: the time.

    Returns:
        The state and the runs never started, or ``Unparseable`` when an answer is
        not runs.
    """
    try:
        others = others_of(texts.queued)
        asked = frozenset(unstarted.candidates(others, texts.finished, now))
        states = [unstarted.run_state(r, asked, texts.started, now) for r in others]
        waiting = [x for x in states if isinstance(x, unstarted.Waiting)]
        busy = sum(isinstance(x, unstarted.Running) for x in states)
        c = counted(waiting, busy, texts)
    except Bad as bad:
        return Reading(pressure=unparseable(bad, 0))
    pressure = NAMED[(c.jobs > 0, c.runs > 0 and c.running == 0)](c)
    never = tuple(x for x in states if isinstance(x, unstarted.NeverStarted))
    return Reading(pressure=pressure, never_started=never)


def read(run: Runner, repo: str, now: datetime.datetime) -> Reading:
    """Read the runners of a repository into their state.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        now: the time.

    Returns:
        The state, and the runs never started.
    """
    base = f"repos/{repo}/actions/runs"
    queued = get(run, f"{base}?status=queued&{PAGE}")
    running = get(run, f"{base}?status=in_progress&{PAGE}")
    try:
        ids = merge_group_ids([queued, running])
        finished, started = unstarted_texts(run, base, others_of(queued), now)
    except Bad as bad:
        return Reading(pressure=unparseable(bad, 0))
    jobs = [get(run, f"{base}/{i}/jobs?{PAGE}") for i in ids]
    texts = Texts(
        queued=queued, running=running, jobs=jobs, finished=finished, started=started
    )
    return named(texts, now)


def unstarted_texts(
    run: Runner, base: str, others: Sequence[Fields], now: datetime.datetime
) -> tuple[Mapping[str, str], Mapping[int, str]]:
    """Read what says whether a queued run was never started (keyword: never-started).

    Args:
        run: runs ``gh``.
        base: the path of the runs of the repository.
        others: the queued runs that are not of a merge queue.
        now: the time.

    Returns:
        The completed runs of each head of an old run, and the jobs of each run
        that may never have started.
    """
    finished = {
        h: get(run, f"{base}?head_sha={h}&status=completed&{PAGE}")
        for h in unstarted.old_heads(others, now)
    }
    asked = unstarted.candidates(others, finished, now)
    return finished, {i: get(run, f"{base}/{i}/jobs?{PAGE}") for i in asked}
