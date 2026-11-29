"""What names a PR, and what a review records of it."""

import dataclasses
from collections.abc import Sequence


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Ref:
    """A ticket named in full.

    Attributes:
        repo: ``owner/name``.
        number: the ticket.
    """

    repo: str
    number: int


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Handle:
    """What names a PR and what it says it fixes.

    Attributes:
        number: its number.
        head: its head sha.
        branch: its branch.
        fixes: the tickets its body fixes.
    """

    number: int
    head: str
    branch: str
    fixes: Sequence[Ref]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Job:
    """One job of a workflow run.

    Attributes:
        name: the check's name.
        id: the job's number.
    """

    name: str
    id: int


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Queued:  # noqa: SLD801
    """Approved and green, and auto-merge is enabled: the queue merges it.

    Attributes:
        pr: the PR.
    """

    pr: Handle


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Queueable:
    """Approved, ready, every check green, and the base branch requires a queue.

    Attributes:
        pr: the PR.
        repo: ``owner/name``, for the brief that enables auto-merge.
    """

    pr: Handle
    repo: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Input:
    """A branch a failed check's workflow checks out, as the edge read it.

    Attributes:
        check: the name of the failed check.
        repo: ``owner/name`` of the branch's repository.
        commits: the newest commits of the branch.
        tree: the files of the branch.
        own: the files of the PR's head.
        notes: what the failed check run says of its failed lines.
    """

    check: str
    repo: str
    commits: str
    tree: str
    own: str
    notes: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Cause:
    """A file of another repository that a failed check says is the cause.

    Attributes:
        check: the name of the failed check.
        repo: ``owner/name`` of the repository that holds the file.
        path: the file.
        message: what the check says.
    """

    check: str
    repo: str
    path: str
    message: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Reds:
    """What the inputs of the failed checks say of why they failed.

    Attributes:
        jobs: the failed jobs that started before an input they read changed.
        causes: the failures a file of another repository causes.
    """

    jobs: Sequence[Job]
    causes: Sequence[Cause]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class CrossRepo:
    """A check failed because of a file of another repository.

    Attributes:
        pr: the PR.
        causes: each such failure and the file that causes it.
    """

    pr: Handle
    causes: Sequence[Cause]
