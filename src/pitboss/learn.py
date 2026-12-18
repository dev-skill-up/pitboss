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
from .handles import Failed, Input, Note
from . import workflows
from .fields import CHECK_TEXT, CHECK_TEXT_OR_EMPTY, RUN_TEXT, text_of, whole
from .bad import Bad, Fields
from .causes import JOB, job_of, wants_log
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
    repo, path, ref = where
    text = file_at(get, repo, path, ref)
    found = list(workflows.floating(text, own))
    if depth:
        for called in workflows.called(text, repo, ref):
            found.extend(floats(get, own, called, depth - 1))
    return found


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
    found = JOB.search(CHECK_TEXT_OR_EMPTY(row, "details_url"))
    if found is None:
        return []
    run = one(kinds.Source.RUNS, get(f"repos/{repo}/actions/runs/{found.group(1)}"))
    path = RUN_TEXT(run, "path").split("@")[0]
    where = (repo, path, RUN_TEXT(run, "head_sha"))
    return sorted(set(floats(get, repo, where, DEPTH)))


def note_of(get: Get, logs: Get, repo: str, row: Fields) -> Note:
    """Read what one failed check run says of its failed lines, and its job.

    The job's log is read only when nothing else can say the run lost its runner
    (``causes.wants_log``): a later attempt, or a run cancelled or said lost, never
    needs it.

    Args:
        get: reads one REST path.
        logs: reads one REST path whose answer is text.
        repo: ``owner/name`` of the PR.
        row: the failed check run.

    Returns:
        Its name, annotations, its job of Actions (its attempt) and the job's log.
    """
    job = job_of(row)
    root = f"repos/{repo}/actions/jobs/{job}"
    read = Note(
        check=CHECK_TEXT(row, "name"),
        text=annotations_of(get, repo, row),
        job=get(root) if job else "",
    )
    wanted = job and log_wanted(row, read)
    return dataclasses.replace(read, log=logs(f"{root}/logs")) if wanted else read


def log_wanted(row: Fields, read: Note) -> bool:
    """Say whether the log of a failed run's job is to be read.

    Args:
        row: the failed check run.
        read: what was read of it, before the log.

    Returns:
        Whether only the log can say it lost its runner; a job or annotations the
        parser cannot read make it say so first, so no log is read.
    """
    try:
        return wants_log(row, read)
    except Bad:
        return False


def notes(get: Get, logs: Get, repo: str, checks: str) -> Sequence[Note]:
    """Read what each failed check run says of its failed lines.

    A check that cannot be read says nothing, so the check is left as it is.

    Args:
        get: reads one REST path.
        logs: reads one REST path whose answer is text.
        repo: ``owner/name`` of the PR.
        checks: the check runs of its head.

    Returns:
        Each failed check's name, annotations, job and log.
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
