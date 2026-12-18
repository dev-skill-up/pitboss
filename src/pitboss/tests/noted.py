"""The notes the edge reads of a PR's failed check runs, for the tests."""

import dataclasses

from pitboss import learn
from pitboss.seen import Texts

# The log of a failed job, as ``runner.text`` reads it: its one line is the failure.
FAILED_LOG = '[{"text": "##[error]Process completed with exit code 1.\\n"}]'
FIRST = '[{"run_attempt": 1}]'  # the answer for a job on its first attempt


def with_notes(texts: Texts) -> Texts:
    """Give each failed check run of a PR the note the edge reads of it.

    Args:
        texts: the answers for the PR.

    Returns:
        The same, each failed run with no annotations, its job on its first
        attempt (``FIRST``) and ``FAILED_LOG`` as its job's log.
    """
    notes = learn.notes(answer, lambda path: FAILED_LOG, "o/r", texts.checks)
    return dataclasses.replace(
        texts, failed=dataclasses.replace(texts.failed, notes=notes)
    )


def answer(path: str) -> str:
    """Answer a read of a failed run: its job's, else none.

    Args:
        path: the path.

    Returns:
        ``FIRST`` for a job, ``[]`` for anything else.
    """
    return FIRST if "/actions/jobs/" in path else "[]"
