"""The notes the edge reads of a PR's failed check runs, for the tests."""

import dataclasses
from collections.abc import Sequence

from pitboss import learn
from pitboss.handles import Note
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
    """Answer a read of a failed run: its job's, else none.

    Args:
        path: the path.

    Returns:
        ``FIRST`` for a job, ``[]`` for anything else.
    """
    return FIRST if "/actions/jobs/" in path else "[]"
