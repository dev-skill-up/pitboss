"""What names a PR, and what a review records of it."""

import dataclasses

import types
from collections.abc import Mapping, Sequence, Set


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Ref:
    """A ticket named in full.

    Attributes:
        repo: ``owner/name``.
        number: the ticket.
    """

    repo: str
    number: int


def folded(repo: str) -> str:
    """Name a repository as one string whatever its case, as GitHub does (ref-case).

    Args:
        repo: ``owner/name`` in any case.

    Returns:
        The name folded.
    """
    return repo.casefold()


def ticket_ref(repo: str, number: int) -> Ref:
    """Name a ticket, its repository folded, so two names of it are one (ref-case).

    Args:
        repo: ``owner/name`` in any case.
        number: the ticket.

    Returns:
        The ref.
    """
    return Ref(repo=folded(repo), number=number)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Handle:
    """What names a PR and what it says it fixes.

    Attributes:
        number: its number.
        head: its head sha.
        branch: its branch.
        fixes: the tickets its body fixes.
        base: its base branch, empty when it does not say.
    """

    number: int
    head: str
    branch: str
    fixes: Sequence[Ref]
    base: str = ""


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
class FilesRead:
    """The workflow files of a failed run, read (keyword: before-tree).

    Attributes:
        run: the answer for the run, which names its event.
        files: its workflow file at the head and each file it calls.
        own: the paths of those that are in the PR's repository.
    """

    run: str
    files: Sequence[str]
    own: Sequence[str]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class FilesUnread:
    """The workflow files of a failed run, one of which was not read (before-tree).

    Attributes:
        run: the answer for the run, which names its event.
        why: what the parser says of it, the arguments of its ``bad.Bad``.
    """

    run: str
    why: Sequence[object]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Note:
    """What a failed check run says of its failed lines, as the edge read it.

    Attributes:
        check: the name of the failed check.
        text: the annotations of the check run.
        repo: ``owner/name`` of the PR.
        job: the answer for its job of Actions, which names its attempt; empty for
            a run that is no job of Actions.
        log: the log of that job, as ``runner.text`` reads it; empty likewise.
        workflows: the run's workflow files, asked for when its log is, or why one
            was not read; none when they were not asked for (keyword: before-tree).
    """

    check: str
    text: str
    repo: str
    job: str = ""
    log: str = ""
    workflows: FilesRead | FilesUnread | None = None


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Failed:
    """What was read of why the checks of a PR's head failed, as the edge read it.

    Attributes:
        learned: each branch a failed check's workflow checks out, as read.
        notes: what each failed check run says of its failed lines, as read.
        dispatched: the ``workflow_dispatch`` runs of the head (dispatch-again).
    """

    learned: Sequence[Input] = ()
    notes: Sequence[Note] = ()
    dispatched: str = "[]"


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Unsecreted:
    """A failure for a secret that a Dependabot PR's run is not given.

    Attributes:
        check: the name of the failed check.
        secret: the secret the failed line names.
        message: the failed line.
    """

    check: str
    secret: str
    message: str


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Reds:
    """What the inputs of the failed checks say of why they failed.

    Attributes:
        jobs: the failed jobs that started before an input they read changed.
        causes: the failures a file of another repository causes.
        secrets: the failures of a Dependabot PR for a secret its run is not given.
        recheck: the jobs to run again by themselves, in done workflow runs: first
            those of ``unfinished`` (keyword: before-tree), then the job of the
            newest run of ``check-ready`` when it failed in a done run that started
            before the newest trusted comment in a form: it read the PR before it
            was ready (keyword: check-ready), or any failed run of a PR with
            auto-merge on and no queue entry (pitboss#660).
        failed_ready: that job when its run started after that comment: it read
            the PR as it is.
        queued: the failed runs of a PR bound for the merge queue, which
            ``check-ready`` reads of its own PR too (pitboss#660).
        unfinished: the jobs whose newest run ended with no verdict on the PR, on
            their first attempt: cancelled, their runner lost (pitboss#595), or
            failed before any step that may read the PR's tree (pitboss#733).
        again: the failed checks of the head's one dispatched run, which a draft
            that wants its e2e run is dispatched again for (keyword: dispatch-again).
    """

    jobs: Sequence[Job]
    causes: Sequence[Cause]
    secrets: Sequence[Unsecreted]
    recheck: Sequence[Job] = ()
    failed_ready: Sequence[Job] = ()
    queued: Sequence[Job] = ()
    unfinished: Sequence[Job] = ()
    again: Sequence[str] = ()


def explained(reds: Reds) -> Set[str]:
    """Name the failed checks that something other than the PR explains.

    Args:
        reds: why the failed checks failed.

    Returns:
        The checks of the stale jobs, the other repository's files, the secrets
        a Dependabot run is not given and the jobs that ended with no verdict.
    """
    return (
        {j.name for j in [*reds.jobs, *reds.unfinished]}
        | {c.check for c in reds.causes}
        | {u.check for u in reds.secrets}
    )


def unread() -> Mapping[Ref, str]:
    """Say what was read of no item.

    Returns:
        Nothing.
    """
    return types.MappingProxyType({})


Listed = Mapping[int, Sequence[Ref]]


def unlisted() -> Listed:
    """Say what a list of no PR says each fixes.

    Returns:
        Nothing.
    """
    return types.MappingProxyType({})


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Declared:
    """The repository has the label: one PR in flight."""


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Undeclared:
    """The repository has no such label: PRs open as they always did.

    Attributes:
        labels: how many labels it has, none of them the declaration.
    """

    labels: int


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class LabelsUnread:
    """The labels answer could not be read, so it is not known which.

    Attributes:
        bad: what was wrong with it, a ``Bad`` of the source ``LABELS``.
    """

    bad: Exception


# keyword: in-flight; the labels answer decoded once at the edge (pitboss#722).
Flight = Declared | Undeclared | LabelsUnread


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Known:
    """What was read of the items a ticket names.

    Attributes:
        answers: the issue answer of each item it says it waits for or is a piece of.
        plans: the comments of each item it says it is a numbered step of.
        timelines: the timeline answer of each reopened ticket (pitboss#634).
        listed: the tickets each open PR's body says it fixes, read from the list
            of open PRs, so an unparseable PR holds only those (pitboss#704).
        flight: whether the repository keeps one PR in flight, decoded from its
            labels (keyword: in-flight, pitboss#722).
    """

    answers: Mapping[Ref, str] = dataclasses.field(default_factory=unread)
    plans: Mapping[Ref, str] = dataclasses.field(default_factory=unread)
    timelines: Mapping[Ref, str] = dataclasses.field(default_factory=unread)
    listed: Listed = dataclasses.field(default_factory=unlisted)
    flight: Flight = Undeclared(labels=0)


def waits_of(on: Sequence[Ref]) -> str:
    """Name the items a PR cannot be worked on until.

    Args:
        on: the items.

    Returns:
        Each as ``owner/name#n``, separated by commas.
    """
    return ", ".join(f"{r.repo}#{r.number}" for r in on)
