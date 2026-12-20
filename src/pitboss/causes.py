"""Why a failed check failed, by what its workflow reads (keyword: moved-input).

A failed job of a Dependabot PR that names a secret it lacks is not a failure to fix
either (keyword: dependabot-secrets): GitHub gives a Dependabot run its own secret
store, not the repository's Actions secrets (quire#1122), so the checks are run
again as a person, by ``workflow_dispatch``.

A failed job that started before an input it reads changed is stale. A failure whose
lines name a file of another repository that the PR does not have is that file's.

A newest run that was cancelled, or whose runner was lost (its annotations say so,
or its job's log has the runner's shutdown line, quire#1357), ended with no verdict
on the PR (pitboss#595): on its first attempt its job is run again by itself. A later
attempt that ends the same way is a failure. A job or a log GitHub withholds (403,
410) says nothing of a lost runner, so its run is a failure, as before the log was read.

A job that failed, on its first attempt, before any step that may read the PR's
tree ran (keyword: before-tree; bats-lang/quire#1505, whose runner could not reach
github.com in ``Set up bats``) ended with no verdict on the PR the same way. Which
steps may read it is the workflow file's at the head (``workflows.untouched``), never
a step's name or a log line: a checkout of the PR's repository, an action of it or a
``run:`` step.

An approved draft that wants its e2e run is dispatched (``DRAFT_NEEDS_E2E``). A failed
check of the one ``workflow_dispatch`` run of its head (keyword: dispatch-again;
bats-lang/quire#1492, whose runners could not reach github.com) is not yet one the PR
must fix. The draft reads as it did before the run, so ``act`` names DISPATCH, as
``check-ready`` does, which does not look at the checks (pitboss#728). A second
dispatched run of the head that fails is a failure for good (``CHECK_RED``), so a
failure of the PR's own is not dispatched without end: again once, as for a lost
runner, and a failure after.
"""

import datetime
import re
from collections.abc import Sequence, Set

from . import handles
from . import kinds
from . import workflows
from .handles import Cause, Input, Note, Unsecreted
from .bad import Fields
from .fields import (
    CHECK_MOMENT,
    CHECK_TEXT,
    CHECK_TEXT_OR_EMPTY,
    moment,
    text_of,
    text_or_empty,
    whole,
)
from .reading import items, joined, object_of, one

JOB = re.compile(r"/actions/runs/(\d+)/job/(\d+)")
LOST = (
    "The hosted runner lost communication with the server",
    "The runner has received a shutdown signal",
)
DEPENDABOT = "dependabot[bot]"
MISSING = re.compile(r"\bNo ([A-Z][A-Z0-9_]*) secret\b")
PATH = re.compile(r"[\w.-]+(?:/[\w.-]+)+")
SHUTDOWN = re.compile(
    r"^\S+ ##\[error\]The runner has received a shutdown signal\.", re.MULTILINE
)
WITHHELD = re.compile(r"^gh: .*\(HTTP (?:403|410)\)$", re.MULTILINE)
EPOCH = kinds.EPOCH


def changed_at(answer: str) -> datetime.datetime:
    """Read when the newest commit of an answer was made.

    Args:
        answer: the commits of a branch, or one commit.

    Returns:
        The newest committer date.
    """
    src = kinds.Source.COMMITS
    dates = [
        moment(
            src,
            object_of(
                src,
                "committer",
                object_of(src, "commit", c.get("commit")).get("committer"),
            ),
            "date",
        )
        for c in joined(src, answer)
    ]
    return max(dates, default=EPOCH)


def numbers_of(row: Fields) -> tuple[int, int]:
    """Read the workflow run and the job a check run is of.

    Args:
        row: a check run.

    Returns:
        The run's number and the job's, 0 and 0 when it is not a job of Actions.
    """
    found = JOB.search(CHECK_TEXT_OR_EMPTY(row, "details_url"))
    return (int(found.group(1)), int(found.group(2))) if found else (0, 0)


def job_of(row: Fields) -> int:
    """Read the job a check run is of.

    Args:
        row: a check run.

    Returns:
        The job's number, 0 when the run is not a job of Actions.
    """
    return numbers_of(row)[1]


def again(reds: Sequence[Fields], dispatched: str) -> Sequence[str]:
    """Name the failed checks of the head's one dispatched run (dispatch-again).

    Args:
        reds: the newest run of each failed check.
        dispatched: the ``workflow_dispatch`` runs of the head.

    Returns:
        The names of the failed checks that are jobs of that run; none when the
        head has no dispatched run, or more than one.
    """
    runs = {
        whole(kinds.Source.RUNS, r, "id") for r in joined(kinds.Source.RUNS, dispatched)
    }
    only = runs if len(runs) == 1 else set()
    return [CHECK_TEXT(c, "name") for c in reds if numbers_of(c)[0] in only]


def moved_jobs(
    reds: Sequence[Fields], learned: Sequence[Input]
) -> Sequence[handles.Job]:
    """Name the failed jobs that started before an input they read changed.

    Args:
        reds: the newest run of each failed check.
        learned: the branches the failed checks read.

    Returns:
        Each such job; a run with no job of Actions cannot be run again by itself
        and is not one.
    """
    moved: dict[str, datetime.datetime] = {}
    for each in learned:
        moved[each.check] = max(moved.get(each.check, EPOCH), changed_at(each.commits))
    return [
        handles.Job(name=name, id=job_of(row))
        for row in reds
        if (name := CHECK_TEXT(row, "name")) in moved
        and job_of(row)
        and CHECK_MOMENT(row, "started_at") < moved[name]
    ]


def paths_of(answer: str) -> Set[str]:
    """Read the files of a branch.

    Args:
        answer: its tree.

    Returns:
        The paths.
    """
    return {
        text_of(kinds.Source.TREE, f, "path") for f in joined(kinds.Source.TREE, answer)
    }


def found_in(each: Input) -> Sequence[Cause]:
    """Name the files of one branch that the failed lines of a check name.

    A path in a failed line is the other repository's when its branch has the file
    and the PR's head does not.

    Args:
        each: the branch a failed check read.

    Returns:
        Each file once, with the line that names it.
    """
    theirs = paths_of(each.tree) - paths_of(each.own)
    said: dict[str, str] = {}
    for note in joined(kinds.Source.ANNOTATIONS, each.notes):
        line = text_or_empty(kinds.Source.ANNOTATIONS, note, "message")
        said.update({p: line for p in PATH.findall(line) if p in theirs})
    return [
        Cause(check=each.check, repo=each.repo, path=p, message=m)
        for p, m in said.items()
    ]


def causes_of(
    reds: Sequence[Fields], learned: Sequence[Input], jobs: Sequence[handles.Job]
) -> Sequence[Cause]:
    """Name the failures that a file of another repository causes.

    A stale job is not a failure to fix, so it is not one.

    Args:
        reds: the newest run of each failed check.
        learned: the branches the failed checks read.
        jobs: the stale jobs.

    Returns:
        Each failed check, the repository and the file, once.
    """
    names = {CHECK_TEXT(row, "name") for row in reds}
    fresh = names - {j.name for j in jobs}
    crossed = [found_in(each) for each in learned if each.check in fresh]
    return [c for found in crossed for c in found]


def secret_failures(notes: Sequence[Note], again: Set[str]) -> Sequence[Unsecreted]:
    """Name the failures that a secret a Dependabot run is not given causes.

    A failed line that says ``No NAME secret`` is one; a stale job is run again by
    itself, so it is not.

    Args:
        notes: what each failed check run says of its failed lines.
        again: the failed checks that run again by themselves.

    Returns:
        Each failed check, the secret and the line, once.
    """
    src = kinds.Source.ANNOTATIONS
    return [
        Unsecreted(check=n.check, secret=found.group(1), message=line)
        for n in notes
        if n.check not in again
        for note in joined(src, n.text)
        if (found := MISSING.search(line := text_or_empty(src, note, "message")))
    ]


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
    """Say whether only its job's log can say a failed run lost its runner.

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
    reds: Sequence[Fields], notes: Sequence[Note]
) -> tuple[Sequence[Fields], Sequence[Fields]]:
    """Split the failed runs by whether they ended with no verdict on the PR.

    A run with no job of Actions cannot be run again by itself and is not one.

    Args:
        reds: the newest run of each failed check.
        notes: what each failed check run says, and its job.

    Returns:
        The runs that were cancelled or lost their runner, on their job's first
        attempt, and the others.
    """
    said = {n.check: n for n in notes}
    unread = Note(check="", text="[]")
    ended = [
        row
        for row in reds
        if job_of(row) and no_verdict(row, said.get(CHECK_TEXT(row, "name"), unread))
    ]
    return ended, [row for row in reds if row not in ended]


def no_verdict(row: Fields, note: Note) -> bool:
    """Say whether a failed run of a job ended with no verdict, on a first attempt.

    The attempt is read first, so a later attempt never needs its log.

    Args:
        row: the check run.
        note: what it says, its job and its job's log; a job or a log that was
            not read, and not withheld, cannot be read.

    Returns:
        Whether, on its job's first attempt, it was cancelled or lost its runner.
    """
    return first_attempt(note) and (
        said_lost(row, note) or logged_lost(note) or before_tree(note)
    )


def before_tree(note: Note) -> bool:
    """Say whether a job failed before any step that may read the PR's tree ran.

    Args:
        note: what was read of the run: its job and the workflow files.

    Returns:
        What ``workflows.untouched`` says of its steps (keyword: before-tree).
    """
    src = kinds.Source.RUNS
    steps = items(src, "steps", one(src, note.job).get("steps", []))
    ran = [
        (text_of(src, s, "name"), text_or_empty(src, s, "conclusion")) for s in steps
    ]
    return workflows.untouched(note.workflows, note.repo, ran)


def reds_of(
    runs: Sequence[Fields],
    learned: Sequence[Input],
    notes: Sequence[Note],
    author: str,
) -> handles.Reds:
    """Say why the failed checks failed, by what their workflows read.

    Args:
        runs: the newest run of each failed check.
        learned: the branches the failed checks read.
        notes: what each failed check run says of its failed lines.
        author: who opened the PR; only a Dependabot PR lacks secrets.

    Returns:
        The stale jobs, the failures another repository's file causes and the
        failures for a secret a Dependabot run is not given.
    """
    jobs = moved_jobs(runs, learned)
    given = {DEPENDABOT: notes}.get(author, [])
    return handles.Reds(
        jobs=jobs,
        causes=causes_of(runs, learned, jobs),
        secrets=secret_failures(given, {j.name for j in jobs}),
    )
