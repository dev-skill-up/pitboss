"""Why a failed check failed, by what its workflow reads (keyword: moved-input).

A failed job of a Dependabot PR that names a secret it lacks is not a failure to fix
either (keyword: dependabot-secrets): GitHub gives a Dependabot run its own secret
store, not the repository's Actions secrets (quire#1122), so the checks are run
again as a person, by ``workflow_dispatch``.

A failed job that started before an input it reads changed is stale. A failure whose
lines name a file of another repository that the PR does not have is that file's.
"""

import datetime
import re
from collections.abc import Sequence, Set

from . import handles
from . import kinds
from .handles import Cause, Input, Note, Unsecreted
from .bad import Fields
from .fields import (
    CHECK_MOMENT,
    CHECK_TEXT,
    CHECK_TEXT_OR_EMPTY,
    moment,
    text_of,
    text_or_empty,
)
from .reading import joined, object_of

JOB = re.compile(r"/actions/runs/(\d+)/job/(\d+)")
DEPENDABOT = "dependabot[bot]"
MISSING = re.compile(r"\bNo ([A-Z][A-Z0-9_]*) secret\b")
PATH = re.compile(r"[\w.-]+(?:/[\w.-]+)+")
EPOCH = datetime.datetime.min.replace(tzinfo=datetime.UTC)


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


def job_of(row: Fields) -> int:
    """Read the job a check run is of.

    Args:
        row: a check run.

    Returns:
        The job's number, 0 when the run is not a job of Actions.
    """
    found = JOB.search(CHECK_TEXT_OR_EMPTY(row, "details_url"))
    return int(found.group(2)) if found else 0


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
