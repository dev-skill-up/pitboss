"""The edge's reading of what a failed run read (keyword: workflow-inputs).

The workflow file a failed run ran says which branches it checked out as data; this
reads the file at the run's commit and then the newest commits of those branches, so
the parser can say whether one changed after the run began.
"""

import base64
from collections.abc import Callable, Sequence

from . import states as s
from .handles import Input
from . import workflows
from .fields import text_of, text_or_empty, whole
from .bad import Bad, Fields
from .causes import JOB
from .lights import red_runs
from .reading import one

Get = Callable[[str], str]
DEPTH = 3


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
    answer = one(s.Source.WORKFLOW, get(f"repos/{repo}/contents/{path}?ref={ref}"))
    return base64.b64decode(text_of(s.Source.WORKFLOW, answer, "content")).decode()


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
    notes = get(
        f"repos/{repo}/check-runs/{whole(s.Source.CHECKS, row, 'id')}/annotations"
    )
    check = text_of(s.Source.CHECKS, row, "name")
    return [read_input(get, (check, r, ref), own, notes) for r, ref in found]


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
    found = JOB.search(text_or_empty(s.Source.CHECKS, row, "details_url"))
    if found is None:
        return []
    run = one(s.Source.RUNS, get(f"repos/{repo}/actions/runs/{found.group(1)}"))
    path = text_of(s.Source.RUNS, run, "path").split("@")[0]  # noqa: SLD801
    where = (repo, path, text_of(s.Source.RUNS, run, "head_sha"))  # noqa: SLD801
    return sorted(set(floats(get, repo, where, DEPTH)))
