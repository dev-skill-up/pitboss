"""The notes the edge reads of a PR's failed check runs, for the tests."""

import base64
import dataclasses
import json
from collections.abc import Sequence

from pitboss import learn, workflows
from pitboss.handles import FilesRead, Note
from pitboss.seen import Texts

# The log of a failed job, as ``runner.text`` reads it: its one line is the failure.
FAILED_LOG = '[{"text": "##[error]Process completed with exit code 1.\\n"}]'
# The answer for a job on its first attempt, none of whose steps failed.
FIRST = '[{"run_attempt": 1, "steps": []}]'
# The answers for its run and its workflow file, which names no step (before-tree).
WORKFLOW = "jobs:\n"
CONTENT = base64.b64encode(WORKFLOW.encode()).decode()
READABLE = {
    "/actions/jobs/": FIRST,
    "/actions/runs/": json.dumps(
        [{"event": "pull_request", "path": ".github/workflows/c.yml", "head_sha": "h"}]
    ),
    "/contents/": json.dumps([{"content": CONTENT}]),
}
FILES = FilesRead(
    run=READABLE["/actions/runs/"], files=[WORKFLOW], own=[".github/workflows/c.yml"]
)


def jobs_in(items: str) -> Sequence[Sequence[workflows.Step]]:
    """Read the jobs of a workflow file of one job, of a PR of o/r.

    Args:
        items: the items under its ``steps:``, their dashes at the first column.

    Returns:
        The steps of each job read.
    """
    rows = "".join(f"      {row}\n" for row in items.splitlines())
    return workflows.jobs_of(f"--- # c\njobs:\n  one:\n    steps:\n{rows}", "o/r")


def with_notes(texts: Texts) -> Texts:
    """Give each failed check run of a PR the note the edge reads of it.

    Args:
        texts: the answers for the PR.

    Returns:
        The same, each failed run with no annotations, its job on its first
        attempt (``FIRST``) and ``FAILED_LOG`` as its job's log.
    """
    return noted_as(
        texts, learn.notes(answer, lambda path: FAILED_LOG, "o/r", texts.checks)
    )


def noted_as(texts: Texts, notes: Sequence[Note]) -> Texts:
    """Give the failed check runs of a PR the notes the edge read of them.

    Args:
        texts: the answers for the PR.
        notes: the notes.

    Returns:
        The same, with those notes.
    """
    return dataclasses.replace(
        texts, failed=dataclasses.replace(texts.failed, notes=notes)
    )


def answer(path: str) -> str:
    """Answer a read of a failed run: its job's, its run's and its file's, else none.

    Args:
        path: the path.

    Returns:
        The one of ``READABLE``, ``[]`` for anything else.
    """
    return next((said for part, said in READABLE.items() if part in path), "[]")
