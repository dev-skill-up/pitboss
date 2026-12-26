"""The edge's reading of what a failed run read (keyword: workflow-inputs).

The workflow file a failed run ran says which branches it checked out as data; this
reads the file at the run's commit and then the newest commits of those branches, so
the parser can say whether one changed after the run began.
"""

import base64
import dataclasses
import functools
from collections.abc import Callable, Sequence

from . import kinds
from .handles import Failed, FilesRead, FilesUnread, Input, Note
from . import workflows
from .fields import CHECK_TEXT, RUN_TEXT, job_of, numbers_of, text_of, whole
from .bad import Bad, Fields
from .ended import wants_log
from .lights import red_runs
from .reading import one
from .runner import Runner, get as runner_get, text as runner_text

Get = Callable[[str], str]
DEPTH = 3
# The workflow_dispatch runs of a head (keyword: dispatch-again).
DISPATCHED = "actions/runs?head_sha={}&event=workflow_dispatch&per_page=100"


def file_at(get: Get, repo: str, path: str, ref: str) -> str:
    """Read one file of a repository.

    Args:
        get: reads one REST path.
        repo: ``owner/name``.
        path: the file.
        ref: the commit or branch.

    Returns:
        Its text.
    """
    answer = one(kinds.Source.WORKFLOW, get(f"repos/{repo}/contents/{path}?ref={ref}"))
    return base64.b64decode(text_of(kinds.Source.WORKFLOW, answer, "content")).decode()


def workflow_texts(get: Get, where: tuple[str, str, str], depth: int) -> Sequence[str]:
    """Read a workflow file and the workflows it calls.

    Args:
        get: reads one REST path.
        where: the repository, the path and the commit of the workflow file.
        depth: how many levels of called workflows to follow.

    Returns:
        The text of each file, the first one first.
    """
    return [text for _, text in workflow_files(get, where, depth)]


def workflow_files(
    get: Get, where: tuple[str, str, str], depth: int
) -> Sequence[tuple[tuple[str, str, str], str]]:
    """Read a workflow file and the workflows it calls, each with where it is.

    Args:
        get: reads one REST path.
        where: the repository, the path and the commit of the workflow file.
        depth: how many levels of called workflows to follow.

    Returns:
        Where each file is and its text, the first one first.
    """
    repo, path, ref = where
    text = file_at(get, repo, path, ref)
    called = workflows.called(text, repo, ref) if depth else []
    return [
        (where, text),
        *[f for c in called for f in workflow_files(get, c, depth - 1)],
    ]


def floats(
    get: Get, own: str, where: tuple[str, str, str], depth: int
) -> Sequence[tuple[str, str]]:
    """List the branches a workflow, and the workflows it calls, check out.

    Args:
        get: reads one REST path.
        own: ``owner/name`` of the repository the run is in.
        where: the repository, the path and the commit of the workflow file.
        depth: how many levels of called workflows to follow.

    Returns:
        The repository and the ref of each branch.
    """
    return [
        f
        for text in workflow_texts(get, where, depth)
        for f in workflows.floating(text, own)
    ]


def inputs(get: Get, repo: str, head: str, checks: str) -> Sequence[Input]:
    """Read the branches each failed check's workflow checks out.

    A workflow that cannot be read says nothing of what its run read, so the check
    is left as it is.

    Args:
        get: reads one REST path.
        repo: ``owner/name`` of the PR.
        head: the PR's head sha.
        checks: the check runs of its head.

    Returns:
        Each branch, with what the parser needs of it.
    """
    try:
        runs = red_runs(checks)
    except Bad:
        return []
    own = get(f"repos/{repo}/git/trees/{head}?recursive=1")
    return [i for row in runs for i in read_branches(get, repo, own, row)]


def read_branches(get: Get, repo: str, own: str, row: Fields) -> Sequence[Input]:
    """Read the branches the workflow of one failed check checks out.

    Args:
        get: reads one REST path.
        repo: ``owner/name`` of the PR.
        own: the tree of the PR's head.
        row: the failed check run.

    Returns:
        Each branch, none when the workflow cannot be read.
    """
    try:
        found = floating_of(get, repo, row)
    except (Bad, ValueError):
        return []
    notes = annotations_of(get, repo, row)
    check = text_of(kinds.Source.CHECKS, row, "name")
    return [read_input(get, (check, r, ref), own, notes) for r, ref in found]


def annotations_of(get: Get, repo: str, row: Fields) -> str:
    """Read what a failed check run says of the lines that failed.

    Args:
        get: reads one REST path.
        repo: ``owner/name`` of the PR.
        row: the failed check run.

    Returns:
        Its annotations.
    """
    return get(
        f"repos/{repo}/check-runs/{whole(kinds.Source.CHECKS, row, 'id')}/annotations"
    )


def read_input(get: Get, what: tuple[str, str, str], own: str, notes: str) -> Input:
    """Read one branch a failed check's workflow checks out.

    Args:
        get: reads one REST path.
        what: the check, the repository and the ref.
        own: the tree of the PR's head.
        notes: the annotations of the check.

    Returns:
        The input.
    """
    check, repo, ref = what
    return Input(
        check=check,
        repo=repo,
        commits=get(f"repos/{repo}/commits/{ref}"),
        tree=get(f"repos/{repo}/git/trees/{ref}?recursive=1"),
        own=own,
        notes=notes,
    )


def floating_of(get: Get, repo: str, row: Fields) -> Sequence[tuple[str, str]]:
    """Read the branches the workflow of a failed run checks out.

    Args:
        get: reads one REST path.
        repo: ``owner/name`` of the PR.
        row: the failed check run.

    Returns:
        The repository and the ref of each, none when the run is not a job of Actions.
    """
    run = numbers_of(row)[0]
    if not run:
        return []
    return sorted(set(floats(get, repo, where_of(get, repo, str(run)), DEPTH)))


def where_of(get: Get, repo: str, run: str) -> tuple[str, str, str]:
    """Read where the workflow file of a run is.

    Args:
        get: reads one REST path.
        repo: ``owner/name`` of the PR.
        run: the run's number.

    Returns:
        The repository, the path and the head the run ran at.
    """
    return where_in(repo, get(f"repos/{repo}/actions/runs/{run}"))


def where_in(repo: str, answer: str) -> tuple[str, str, str]:
    """Read where the workflow file of a run is, from the answer for the run.

    Args:
        repo: ``owner/name`` of the PR.
        answer: the answer for the run.

    Returns:
        The repository, the path and the head the run ran at.
    """
    run = one(kinds.Source.RUNS, answer)
    return (repo, RUN_TEXT(run, "path").split("@")[0], RUN_TEXT(run, "head_sha"))


def files_of(get: Get, repo: str, row: Fields) -> FilesRead | FilesUnread:
    """Read the workflow files a failed job's steps may come from (before-tree).

    Args:
        get: reads one REST path.
        repo: ``owner/name`` of the PR.
        row: the failed check run, a job of Actions.

    Returns:
        The answer for the run, its file at its head, the files it calls and the
        paths of those in the PR's repository; or which of them was not read.
    """
    answer = get(f"repos/{repo}/actions/runs/{numbers_of(row)[0]}")
    try:
        read = workflow_files(get, where_in(repo, answer), DEPTH)
    except Bad as bad:
        return FilesUnread(run=answer, why=bad.args)
    except ValueError as bad:
        why = (kinds.Source.WORKFLOW, "content", str(bad))
        return FilesUnread(run=answer, why=why)
    return FilesRead(
        run=answer,
        files=[text for _, text in read],
        own=[path for (at, path, _), _ in read if at.lower() == repo.lower()],
    )


def note_of(get: Get, logs: Get, repo: str, row: Fields) -> Note:
    """Read what one failed check run says of its failed lines, and its job.

    The job's log and the workflow files are read only for a first attempt not
    cancelled or said lost (``ended.wants_log``).

    Args:
        get: reads one REST path.
        logs: reads one REST path whose answer is text.
        repo: ``owner/name`` of the PR.
        row: the failed check run.

    Returns:
        Its name, annotations, the PR's repository, its job of Actions (its
        attempt), and the job's log and workflow files when they are read.
    """
    job = job_of(row)
    root = f"repos/{repo}/actions/jobs/{job}"
    read = Note(
        repo=repo,
        check=CHECK_TEXT(row, "name"),
        text=annotations_of(get, repo, row),
        job=get(root) if job else "",
    )
    wanted = job and log_wanted(row, read)
    return logged(get, logs, row, read) if wanted else read


def logged(get: Get, logs: Get, row: Fields, read: Note) -> Note:
    """Read a failed job's log and the workflow files its steps may come from.

    Args:
        get: reads one REST path.
        logs: reads one REST path whose answer is text.
        row: the failed check run, a job of Actions.
        read: what was read of it before.

    Returns:
        The same, with its log and the files (keyword: before-tree).
    """
    repo = read.repo
    tail = logs(f"repos/{repo}/actions/jobs/{job_of(row)}/logs")
    return dataclasses.replace(read, log=tail, workflows=files_of(get, repo, row))


def log_wanted(row: Fields, read: Note) -> bool:
    """Say whether the log of a failed run's job is to be read.

    Args:
        row: the failed check run.
        read: what was read of it, before the log.

    Returns:
        Whether it is a first attempt not cancelled or said lost; a job or
        annotations the parser cannot read make it say no, so no log is read.
    """
    try:
        return wants_log(row, read)
    except Bad:
        return False


def notes(get: Get, logs: Get, repo: str, checks: str) -> Sequence[Note]:
    """Read each failed check run: its annotations, its job, its log and its files.

    Check runs that cannot be read have no notes, so they are left as they are.

    Args:
        get: reads one REST path.
        logs: reads one REST path whose answer is text.
        repo: ``owner/name`` of the PR.
        checks: the check runs of its head.

    Returns:
        Each failed check's note (``note_of``), which names the repository.
    """
    try:
        return [note_of(get, logs, repo, row) for row in red_runs(checks)]
    except Bad:
        return []


def checked(run: Runner, repo: str, head: str) -> tuple[str, str, Failed]:
    """Read the checks and statuses of a head, and why its checks failed.

    Args:
        run: runs ``gh``.
        repo: ``owner/name`` of the PR.
        head: the PR's head sha, empty when the PR could not be read.

    Returns:
        The check runs and the commit statuses (empty lists without a head), and
        the branches the failed checks read, each failed check's annotations and
        the head's ``workflow_dispatch`` runs (keyword: dispatch-again).
    """
    asked = functools.partial(runner_get, run)
    root = f"repos/{repo}/commits/{head}"
    checks, statuses = [
        asked(f"{root}/{x}") if head else "[]" for x in ("check-runs", "status")
    ]
    return checks, statuses, failed_of(run, repo, head, checks)


def failed_of(run: Runner, repo: str, head: str, checks: str) -> Failed:
    """Read why the checks of a head failed.

    Args:
        run: runs ``gh``.
        repo: ``owner/name`` of the PR.
        head: the PR's head sha, empty when the PR could not be read.
        checks: the check runs of the head.

    Returns:
        The branches the failed checks read, each failed check's annotations and
        the head's ``workflow_dispatch`` runs (keyword: dispatch-again), an empty
        list of them without a head.
    """
    asked = functools.partial(runner_get, run)
    dispatched = asked(f"repos/{repo}/" + DISPATCHED.format(head)) if head else "[]"
    return Failed(
        learned=inputs(asked, repo, head, checks),
        notes=notes(asked, functools.partial(runner_text, run), repo, checks),
        dispatched=dispatched,
    )
