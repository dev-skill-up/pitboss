"""Answers of the workflow runs of a repository, for the tests of the runners."""

import datetime
import json
import pathlib
from collections.abc import Mapping, Sequence

from . import real
from .doubles import Recording

NOW = datetime.datetime(2026, 11, 30, 23, 14, tzinfo=datetime.timezone.utc)
OLDEST = "2026-11-30T20:43:00Z"
HOURS = datetime.timedelta(hours=2, minutes=31)
HEAD = "17ecd973a01e9217a189ce7f12bdea54006e9efc"


def page(name: str, found: Sequence[Mapping[str, object]]) -> str:
    """The answer for some rows, as ``gh api --paginate --slurp`` gives one page.

    Args:
        name: what the page holds, ``workflow_runs`` or ``jobs``.
        found: the rows.

    Returns:
        The answer.
    """
    return json.dumps([{"total_count": len(found), name: found}])


def rows(*each: tuple[int, str, str], status: str = "queued") -> str:
    """The answer for some workflow runs, each of head ``HEAD``, begun when made.

    Args:
        *each: the id, the event and the time each was created.
        status: the status of each, ``queued`` unless given.

    Returns:
        The answer.
    """
    return page("workflow_runs", [{**one_run(*x), "status": status} for x in each])


def one_run(
    number: int, event: str, made: str, head: str = HEAD
) -> Mapping[str, object]:
    """One queued workflow run named ``check``, begun when it was made.

    Args:
        number: its id.
        event: its event.
        made: the time it was created.
        head: its head, ``HEAD`` unless given.

    Returns:
        The run.
    """
    return {
        "id": number,
        "status": "queued",
        "name": "check",
        "event": event,
        "head_sha": head,
        "created_at": made,
        "run_started_at": made,
    }


def jobs(*statuses: str) -> str:
    """The answer for the jobs of a run.

    Args:
        *statuses: the status of each job.

    Returns:
        The answer.
    """
    return page("jobs", [{"id": n, "status": x} for n, x in enumerate(statuses)])


def runs_asked(call: Recording) -> Sequence[Sequence[str]]:
    """Take the calls that asked for workflow runs, of the runners.

    A PR's own read of its head's dispatched runs (keyword: dispatch-again) is not one.

    Args:
        call: what the commands ran.

    Returns:
        Those calls.
    """
    return [
        c
        for c in call.calls
        if "actions/runs" in c[-1] and "event=workflow_dispatch" not in c[-1]
    ]


def saved_run(number: int) -> pathlib.Path:
    """Name the directory of the answers saved for a run of quire.

    Args:
        number: the run's id.

    Returns:
        The directory.
    """
    return real.DATA / "bats-lang" / "quire" / f"runs-{number}"


ANSWERS = saved_run(46930144052)
DEAD_AT = datetime.datetime.fromisoformat("2026-12-02T20:07:00+00:00")
FINISHED = f"head_sha={HEAD}&status=completed"


def answer_of(name: str) -> str:
    """Read an answer GitHub gave for the run it never started (pitboss#600).

    Args:
        name: the answer: ``queued``, ``running``, ``finished`` or ``jobs``.

    Returns:
        Its text, as ``gh api --paginate --slurp`` gave it on 2026-12-02.
    """
    return (ANSWERS / f"{name}.json").read_text()


REAL_DEAD = {
    "status=queued": answer_of("queued"),
    "status=in_progress": answer_of("running"),
    FINISHED: answer_of("finished"),
    "runs/46930144052/jobs": answer_of("jobs"),
}


TAKEN_ANSWERS = saved_run(50014593427)
TAKEN_AT = datetime.datetime.fromisoformat("2026-12-17T09:47:00+00:00")
TAKEN_HEAD = "2f4cbb9e1a4baf9cc5a9e4031b5d03f1760d480f"


def taken_answer(name: str) -> str:
    """Read an answer GitHub gave for a queued run whose jobs ran (pitboss#724).

    Args:
        name: the answer: ``queued``, ``running``, ``finished`` or ``jobs``.

    Returns:
        Its text, as ``gh api --paginate --slurp`` gave it on 2026-12-17 at 09:48Z;
        of ``finished`` (14 completed runs of the head), the first run is kept.
    """
    return (TAKEN_ANSWERS / f"{name}.json").read_text()


REAL_TAKEN = {
    "status=queued": taken_answer("queued"),
    "status=in_progress": taken_answer("running"),
    f"head_sha={TAKEN_HEAD}&status=completed": taken_answer("finished"),
    "runs/50014593427/jobs": taken_answer("jobs"),
}


# 97 queued runs of other events, none in progress: a backlog that holds a push.
BACKLOG = {
    "status=queued": rows(*[(n, "issues", OLDEST) for n in range(97)]),
    "status=in_progress": rows(),
}
