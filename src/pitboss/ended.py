"""Runs that ended with no verdict on the PR (pitboss#595; keyword: before-tree).

A newest run that was cancelled, or whose runner was lost (its annotations say so,
or its job's log has the runner's shutdown line, quire#1357), ended with no verdict
on the PR (pitboss#595): on its first attempt its job is run again by itself. A later
attempt that ends the same way is a failure. A job or a log GitHub withholds (403,
410) says nothing of a lost runner, so its run is a failure, as before the log was read.

A ``pull_request`` job that failed, on its first attempt, before any step that may
read the PR's tree ran (bats-lang/quire#1505, whose runner could not reach github.com
in ``Set up bats``) ended with no verdict the same way. Which steps may read it is the
workflow file's at the head (``workflows.untouched``), never a step's name or a log
line.
"""

import re
from collections.abc import Sequence

from . import kinds
from . import workflows
from .bad import Fields
from .fields import CHECK_TEXT, job_of, text_of, text_or_empty, touches, whole
from .handles import FilesUnread, Note
from .reading import items, joined, one

LOST = (
    "The hosted runner lost communication with the server",
    "The runner has received a shutdown signal",
)
SHUTDOWN = re.compile(
    r"^\S+ ##\[error\]The runner has received a shutdown signal\.", re.MULTILINE
)
WITHHELD = re.compile(r"^gh: .*\(HTTP (?:403|410)\)$", re.MULTILINE)
# A PR's own workflow file names its steps' inputs, as quire's canonical-files.yml
# gives tools-ref to the checkout and Set up bats (keyword: before-tree).
WORKFLOWS = ".github/workflows/"
PULL = "pull_request"  # the one event read where its jobs failed (keyword: before-tree)


def said_lost(row: Fields, note: Note) -> bool:
    """Say whether a failed run was cancelled, or its annotations say it was lost.

    Args:
        row: the check run.
        note: what it says.

    Returns:
        Whether it was cancelled, or a line of its annotations says so.
    """
    src = kinds.Source.ANNOTATIONS
    return CHECK_TEXT(row, "conclusion") == "cancelled" or any(
        lost in text_or_empty(src, line, "message")
        for line in joined(src, note.text)
        for lost in LOST
    )


def withheld(answer: str) -> bool:
    """Say whether GitHub answered that it gives nothing to read.

    Args:
        answer: what a read of a job or of its log gave.

    Returns:
        Whether ``gh`` said the read was refused (403: the token may not read
        Actions) or is gone (410: the log expired); any other failure is no
        answer, which cannot be read.
    """
    return bool(WITHHELD.search(answer))


def first_attempt(note: Note) -> bool:
    """Say whether a failed check run is the first attempt of its job.

    Args:
        note: what was read of it; a job GitHub withheld is no first attempt.

    Returns:
        Whether its job's ``run_attempt`` is 1.
    """
    src = kinds.Source.RUNS
    return not withheld(note.job) and whole(src, one(src, note.job), "run_attempt") == 1


def wants_log(row: Fields, note: Note) -> bool:
    """Say whether its job's log and its workflow files are to be read.

    Args:
        row: the check run.
        note: what was read of it, before its log.

    Returns:
        Whether it is its job's first attempt and neither cancelled nor said lost.
    """
    return first_attempt(note) and not said_lost(row, note)


def logged_lost(note: Note) -> bool:
    """Say whether a job's log has the runner's error line of a shutdown.

    Args:
        note: what was read of the run, and its job's log.

    Returns:
        Whether the line is there; a log GitHub withheld has none.
    """
    logs = kinds.Source.LOGS
    return not withheld(note.log) and bool(
        SHUTDOWN.search(text_of(logs, one(logs, note.log), "text"))
    )


def unfinished(
    reds: Sequence[Fields], notes: Sequence[Note], changed: Sequence[str]
) -> tuple[Sequence[Fields], Sequence[Fields]]:
    """Split the failed runs by whether they ended with no verdict on the PR.

    A run with no job of Actions cannot be run again by itself and is not one.

    Args:
        reds: the newest run of each failed check.
        notes: what each failed check run says, and its job.
        changed: the files the PR changes.

    Returns:
        The runs that, on their job's first attempt, were cancelled, lost their
        runner or failed before any step that may read the PR's tree, and the
        others.
    """
    said = {n.check: n for n in notes}
    unread = Note(check="", text="[]")
    ended = [
        row
        for row in reds
        if job_of(row)
        and no_verdict(row, said.get(CHECK_TEXT(row, "name"), unread), changed)
    ]
    return ended, [row for row in reds if row not in ended]


def no_verdict(row: Fields, note: Note, changed: Sequence[str]) -> bool:
    """Say whether a failed run of a job ended with no verdict, on a first attempt.

    The attempt is read first, so a later attempt never needs its log.

    Args:
        row: the check run.
        note: what it says, its job and its job's log; a job or a log that was
            not read, and not withheld, cannot be read.
        changed: the files the PR changes.

    Returns:
        Whether, on its job's first attempt, it was cancelled, lost its runner or
        failed before any step that may read the PR's tree.
    """
    return first_attempt(note) and (
        said_lost(row, note) or logged_lost(note) or before_tree(note, changed)
    )


def before_tree(note: Note, changed: Sequence[str]) -> bool:
    """Say whether a job failed before any step that may read the PR's tree ran.

    Args:
        note: what was read of the run: its job and the workflow files.
        changed: the files the PR changes; one of its workflow files makes the
            steps its own.

    Returns:
        Whether it is a ``pull_request`` run whose files were read, that changes
        none of its workflow files, and of whose steps ``workflows.untouched`` says
        so; files not read, or not asked for, say nothing of where it failed.
    """
    files = note.workflows
    if isinstance(files, FilesUnread) or files is None:
        return False
    if touches(changed, WORKFLOWS):
        return False
    src = kinds.Source.RUNS
    pulled = text_of(src, one(src, files.run), "event") == PULL
    return pulled and workflows.untouched(files.files, note.repo, steps_of(note.job))


def steps_of(job: str) -> Sequence[tuple[str, str]]:
    """Read the name and the conclusion of each step of a job.

    Args:
        job: the answer for the job.

    Returns:
        Each step's name and conclusion, in order.
    """
    src = kinds.Source.RUNS
    steps = items(src, "steps", one(src, job).get("steps"))
    return [
        (text_of(src, s, "name"), text_or_empty(src, s, "conclusion")) for s in steps
    ]
