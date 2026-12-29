"""A queued run GitHub never started, apart from a backlog (keyword: never-started).

A queued run of an event other than ``merge_group`` is one of two states: it waits
for a runner, or GitHub never started it. GitHub makes a run's jobs when it queues
the run, so a run that waits for a runner has queued jobs (bats-lang/quire run
46930144052 had none for hours, pitboss#600). A run with no job
``NEVER_STARTED_AFTER`` after its latest attempt began (``run_started_at``), while
a run of the same head has completed (GitHub took that event's runs and finished
one), was never started. No runner frees it, so it is no item of a backlog: it
leaves by a new head or a cancel, and runner pressure holds neither. The bound is
only a margin over the seconds GitHub takes to make a run's jobs.

A run held by a concurrency group is not one: GitHub lists it as ``pending``, not
``queued``, and only queued runs are read. The saved run is ``queued``, attempt
1, with ``run_started_at`` 30 minutes after ``created_at``: the re-run asked at
17:27Z, which GitHub answers 409 "Cannot cancel a workflow re-run that has not yet
queued" (verified on 2026-12-02 against the API, issue pitboss#600).

The cost is bounded (keyword: never-started cost): a head completes cheap workflows
within a minute, so nearly every old queued run has a completed run of its head.
Only the ``LOOKED_PER_READ`` runs whose attempt began first are looked at (a dead
run only gets older, so it comes to the front), so a read asks at most that many
heads and that many jobs answers, whatever the backlog.
The others stay ``Waiting``. That can only overstate pressure, never hide it: if
any run looked at waits, the backlog is real; it is wrong only when more than
``LOOKED_PER_READ`` runs are dead and none waits, and each new head or cancel
shrinks that set for the next read.

A queued run with a job in progress is a run in progress (keyword: taken,
pitboss#724): GitHub can list a run as ``queued`` while jobs of it run, when its
matrix waits on its own ``max-parallel`` (bats-lang/quire run 50014593427, a
schedule, had 5 jobs completed, 4 in progress and 16 queued). A candidate whose jobs
read include one ``in_progress`` is ``Running``, counted with the runs in progress: a
runner is busy with it. A ``completed`` job says nothing: a job skipped by its
``if:``, or cancelled, is ``completed`` with no runner, and a staged workflow's later
jobs wait for a runner after its first ones completed, so a run whose jobs are only
completed and queued still waits (``Waiting``). A run whose jobs are not read
(younger than the bound, past ``LOOKED_PER_READ``, or of a head with no completed
run) stays ``Waiting``: for these runs that can overstate pressure, never hide it.
"""

import dataclasses
import datetime
import enum
from collections.abc import Callable, Collection, Mapping, Sequence
from typing import ClassVar

from .bad import Fields
from .fields import moment, text_of, whole
from .kinds import Source, Tag
from .reading import joined

SOURCE = Source.RUNNERS
NEVER_STARTED_AFTER = datetime.timedelta(minutes=10)
LOOKED_PER_READ = 5


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Waiting:
    """A queued run that waits for a runner: an item of a backlog.

    Attributes:
        age: how long it has waited since it was created.
        tag: its tag.
    """

    age: datetime.timedelta
    tag: ClassVar[Tag] = Tag.RUN_WAITING


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class NeverStarted:
    """A queued run GitHub never started: no runner is what it waits for.

    Attributes:
        run: the run's id.
        name: the workflow's name.
        head: the commit it is of.
        age: how long since its latest attempt began.
        tag: its tag.
    """

    run: int
    name: str
    head: str
    age: datetime.timedelta
    tag: ClassVar[Tag] = Tag.RUN_NEVER_STARTED


Run = Waiting | NeverStarted


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Running:
    """A queued run with a job in progress: a runner is busy with it (keyword: taken).

    Attributes:
        run: the run's id.
    """

    run: int


class Standing(enum.Enum):
    """How a queued run stands, by its jobs.

    Attributes:
        NEVER: it has no job: GitHub never started it.
        RUNNING: a job of it is in progress: a runner is busy with it.
        WAITING: it waits for a runner.
    """

    NEVER = enum.auto()
    RUNNING = enum.auto()
    WAITING = enum.auto()


class Status(enum.StrEnum):
    """The status of a run or a job: GitHub writes the name in lower case.

    Attributes:
        QUEUED: it waits.
        IN_PROGRESS: a runner is busy with it (keyword: taken).
        COMPLETED: it ended.
    """

    QUEUED = enum.auto()
    IN_PROGRESS = enum.auto()
    COMPLETED = enum.auto()


def head_of(run: Fields) -> str:
    """Read the commit a run is of.

    Args:
        run: the run.

    Returns:
        Its ``head_sha``.
    """
    return text_of(SOURCE, run, "head_sha")


def began(run: Fields, now: datetime.datetime) -> datetime.timedelta:
    """Say how long since a run's latest attempt began.

    Args:
        run: the run.
        now: the time.

    Returns:
        The time since its ``run_started_at``.
    """
    return now - moment(SOURCE, run, "run_started_at")


def looked(others: Sequence[Fields], now: datetime.datetime) -> Sequence[Fields]:
    """Choose the queued runs past the bound that are looked at.

    Args:
        others: the queued runs that are not of a merge queue.
        now: the time.

    Returns:
        At most ``LOOKED_PER_READ`` of them, the ones whose attempt began first.
    """
    old = [r for r in others if began(r, now) >= NEVER_STARTED_AFTER]
    return sorted(old, key=lambda r: began(r, now), reverse=True)[:LOOKED_PER_READ]


def old_heads(others: Sequence[Fields], now: datetime.datetime) -> Sequence[str]:
    """Name the heads of the runs looked at, each once.

    Args:
        others: the queued runs that are not of a merge queue.
        now: the time.

    Returns:
        Their heads.
    """
    return list(dict.fromkeys(head_of(r) for r in looked(others, now)))


def candidates(
    others: Sequence[Fields], finished: Mapping[str, str], now: datetime.datetime
) -> Sequence[int]:
    """Name the queued runs whose jobs are to be read.

    Args:
        others: the queued runs that are not of a merge queue.
        finished: the answer of the runs of each head of ``old_heads``.
        now: the time.

    Returns:
        The id of each run looked at whose head has completed a run.
    """
    return [
        whole(SOURCE, r, "id")
        for r in looked(others, now)
        if completed_one(joined(SOURCE, finished[head_of(r)]))
    ]


def completed_one(runs: Sequence[Fields]) -> bool:
    """Say whether one of the runs of a head has completed.

    Args:
        runs: the runs.

    Returns:
        Whether one says so of itself.
    """
    return any(text_of(SOURCE, r, "status") == Status.COMPLETED for r in runs)


def run_state(
    run: Fields,
    asked: Collection[int],
    started: Mapping[int, str],
    now: datetime.datetime,
) -> Run | Running:
    """Name the state of a queued run that is not of a merge queue.

    Args:
        run: the run.
        asked: the ids of ``candidates``.
        started: the jobs of each of them, by id.
        now: the time.

    Returns:
        ``NeverStarted`` for a candidate with no job; ``Running`` for a candidate
        with a job in progress (keyword: taken); else ``Waiting``.
    """
    number = whole(SOURCE, run, "id")
    stands = stance_of(joined(SOURCE, started[number])) if number in asked else None
    return STATED[stands or Standing.WAITING](run, now)


def stance_of(jobs: Sequence[Fields]) -> Standing:
    """Say what the jobs of a queued run say of it.

    A run of no job was never started. A run with a job in progress is running,
    though GitHub may still list it as ``queued``: a matrix waits on its own
    ``max-parallel``, not on a runner (bats-lang/quire run 50014593427, pitboss#724).
    Any other run waits for a runner, even with completed jobs beside the queued
    ones, since a completed job may have been skipped with no runner, or be a stage
    whose next jobs wait for one.

    Args:
        jobs: its jobs.

    Returns:
        How it stands.
    """
    if not jobs:
        return Standing.NEVER
    if any(text_of(SOURCE, j, "status") == Status.IN_PROGRESS for j in jobs):
        return Standing.RUNNING
    return Standing.WAITING


def as_waiting(run: Fields, now: datetime.datetime) -> Run:
    """Name the state of a run that waits for a runner.

    Args:
        run: the run.
        now: the time.

    Returns:
        ``Waiting``, with the time since its latest attempt began: a re-run keeps
        the run's ``created_at`` (pitboss#714).
    """
    return Waiting(age=began(run, now))


def as_never_started(run: Fields, now: datetime.datetime) -> Run:
    """Name the state of a run GitHub never started.

    Args:
        run: the run.
        now: the time.

    Returns:
        ``NeverStarted``.
    """
    return NeverStarted(
        run=whole(SOURCE, run, "id"),
        name=text_of(SOURCE, run, "name"),
        head=head_of(run),
        age=began(run, now),
    )


def as_running(run: Fields, now: datetime.datetime) -> Running:
    """Name the state of a queued run with a job in progress (keyword: taken).

    Args:
        run: the run.
        now: the time.

    Returns:
        ``Running``.
    """
    return Running(run=whole(SOURCE, run, "id"))


STATED: Mapping[Standing, Callable[[Fields, datetime.datetime], Run | Running]] = {
    Standing.NEVER: as_never_started,
    Standing.RUNNING: as_running,
    Standing.WAITING: as_waiting,
}
