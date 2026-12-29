"""Whether a PR wants an e2e run, has one going, or has one to show (pitboss#767).

A PR that changes ``e2e/`` files with no ``e2e`` label is shown by a dispatched run. A
run that is not done is waited for: dispatching it again would only replace it, and a
green e2e group of it, or of an older run, says nothing of the groups still running.
"""

from collections.abc import Sequence, Set

from . import kinds
from .facet_types import E2E
from .fields import RUN_TEXT, one_of, whole
from .reading import joined

RUNS = kinds.Source.RUNS
# The statuses of a workflow run that is not done.
GOING = {"queued", "in_progress", "waiting", "pending", "requested"}


def dispatch_running(dispatched: str) -> bool:
    """Say whether a dispatched run of the head is not done.

    Args:
        dispatched: the ``workflow_dispatch`` runs of the head.

    Returns:
        Whether the status of one is not ``completed``.
    """
    known = GOING | {"completed"}
    found = {
        one_of(RUNS, "status", RUN_TEXT(run, "status"), known)
        for run in joined(RUNS, dispatched)
    }
    return bool(found & GOING)


def excused_runs(dispatched: str) -> Set[int]:
    """Say which dispatched runs' failed checks are not yet failures of the PR.

    Args:
        dispatched: the ``workflow_dispatch`` runs of the head.

    Returns:
        The head's one dispatched run (keyword: dispatch-again), or every one while
        one is not done; none when all of several are done.
    """
    runs = {whole(RUNS, run, "id") for run in joined(RUNS, dispatched)}
    return runs if len(runs) == 1 or dispatch_running(dispatched) else set()


def e2e_of(
    files: Sequence[str], labels: Set[str], dispatched: str, succeeded: bool
) -> E2E:
    """Say whether a PR changes e2e files with no e2e label and no e2e run to show.

    Args:
        files: the files it changes.
        labels: its labels.
        dispatched: the ``workflow_dispatch`` runs of its head.
        succeeded: whether an e2e group succeeded at its head.

    Returns:
        The facet, ``RUNNING`` whatever e2e group succeeded.
    """
    changes = any(f.startswith("e2e/") for f in files)
    rows = [
        (not changes or "e2e" in labels, E2E.NOT_WANTED),
        (dispatch_running(dispatched), E2E.RUNNING),
        (succeeded, E2E.NOT_WANTED),
    ]
    return next((x for on, x in rows if on), E2E.WANTED)
