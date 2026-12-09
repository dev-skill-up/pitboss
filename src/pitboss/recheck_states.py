"""The states of a job of a PR's head that ``recheck-ready`` runs again."""

import dataclasses
from typing import ClassVar

from .kinds import Tag


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class RecheckFinished:
    """The newest run of the job is in a workflow run that is done, and did not pass.

    Attributes:
        job: the job's name.
        id: the number of its newest run.
        tag: its tag.
    """

    job: str
    id: int
    tag: ClassVar[Tag] = Tag.RECHECK_FINISHED


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class RecheckRunning:
    """The newest run of the job is in a workflow run with a job not done.

    Attributes:
        job: the job's name.
        id: the number of its newest run.
        tag: its tag.
    """

    job: str
    id: int
    tag: ClassVar[Tag] = Tag.RECHECK_RUNNING


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class RecheckMissing:
    """The head has no run of the job.

    Attributes:
        job: the job's name.
        id: 0, the number of no run.
        tag: its tag.
    """

    job: str
    id: int = 0
    tag: ClassVar[Tag] = Tag.RECHECK_MISSING


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class RecheckPassed:
    """The newest run of the job passed, in a workflow run that is done.

    Run again, it reads the head it read; nothing is run (pitboss#607).

    Attributes:
        job: the job's name.
        id: the number of its newest run.
        tag: its tag.
    """

    job: str
    id: int
    tag: ClassVar[Tag] = Tag.RECHECK_PASSED


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class RecheckSkipped:
    """The newest run of the job is skipped, in a workflow run that is done.

    A rerun keeps the run's event and the results of the job's needs, so its ``if``
    skips it again: a PR that was a draft when its run started stays one to it
    (pitboss#614, keyword: check-ready).

    Attributes:
        job: the job's name.
        id: the number of its newest run.
        tag: its tag.
    """

    job: str
    id: int
    tag: ClassVar[Tag] = Tag.RECHECK_SKIPPED


Recheck = (
    RecheckFinished | RecheckRunning | RecheckMissing | RecheckPassed | RecheckSkipped
)
