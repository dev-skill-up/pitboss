"""The edge's reading of what a failed run read (keyword: workflow-inputs).

The workflow file a failed run ran says which branches it checked out as data; this
reads the file at the run's commit and then the newest commits of those branches, so
the parser can say whether one changed after the run began.
"""

import base64
from collections.abc import Callable, Sequence

from . import states as s
from . import workflows
from .fields import text_of, text_or_empty
from .lights import JOB, Light, check_light, named_by, newest_checks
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


def inputs(get: Get, repo: str, checks: str) -> Sequence[tuple[str, str]]:
    """Read the branches each failed run checked out.

    Args:
        get: reads one REST path.
        repo: ``owner/name`` of the PR.
        checks: the check runs of its head.

    Returns:
        The name of a failed check and the newest commits of one branch it read.
    """
    out: list[tuple[str, str]] = []
    for row in newest_checks(checks):
        found = JOB.search(text_or_empty(s.Source.CHECKS, row, "details_url"))
        if found is None or check_light(row) is not Light.RED:
            continue
        run = one(s.Source.RUNS, get(f"repos/{repo}/actions/runs/{found.group(1)}"))
        path = text_of(s.Source.RUNS, run, "path").split("@")[0]  # noqa: SLD801
        where = (repo, path, text_of(s.Source.RUNS, run, "head_sha"))  # noqa: SLD801
        name = named_by(s.Source.CHECKS, row, "name")
        for r, ref in sorted(set(floats(get, repo, where, DEPTH))):
            out.append((name, get(f"repos/{r}/commits/{ref}")))
    return out
