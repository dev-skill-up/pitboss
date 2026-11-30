"""The states of the runners of a repository: how much waits for one (pressure)."""

import dataclasses
import datetime
from typing import ClassVar

from .kinds import Tag, Unparseable


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Clear:
    """Nothing waits for a runner that holds a write.

    Attributes:
        tag: its tag.
    """

    tag: ClassVar[Tag] = Tag.PRESSURE_CLEAR


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Queue:
    """Jobs of merge queue runs wait for a runner.

    Attributes:
        jobs: how many jobs of ``merge_group`` runs are queued.
        tag: its tag.
    """

    jobs: int
    tag: ClassVar[Tag] = Tag.PRESSURE_QUEUE


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Backlog:
    """Runs of other events wait for a runner and no run is in progress.

    Attributes:
        runs: how many queued runs are not ``merge_group`` runs.
        running: how many runs are in progress, 0 for this state.
        oldest_age: how long the oldest of the queued runs has waited.
        tag: its tag.
    """

    runs: int
    running: int
    oldest_age: datetime.timedelta
    tag: ClassVar[Tag] = Tag.PRESSURE_BACKLOG


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Told:
    """The caller says the runners are under pressure (``--pressure``, deprecated).

    Attributes:
        tag: its tag.
    """

    tag: ClassVar[Tag] = Tag.PRESSURE_TOLD


Pressure = Clear | Queue | Backlog | Told | Unparseable
