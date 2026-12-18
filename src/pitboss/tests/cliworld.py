"""A faked ``gh`` and a command run against it, for the command-line tests."""

import contextlib
import datetime
import io
import json
from collections.abc import Mapping, Sequence
from typing import Protocol

from pitboss import ambients, hub

from . import world
from .doubles import Answering, Table, Writing

HIGH_LABEL = [{"name": "p1"}]


def one_issue(number: int, title: str, body: str = "") -> str:
    """One open ticket with a priority.

    Args:
        number: the ticket.
        title: its title.
        body: its text.

    Returns:
        The answer for it.
    """
    row = {"number": number, "state": "open", "title": title, "labels": HIGH_LABEL}
    return json.dumps([{**row, "body": body} if body else row])


ISSUES = json.dumps(
    [
        [
            {"number": 7, "state": "open", "title": "T", "labels": HIGH_LABEL},
            {"number": 8, "state": "open", "title": "U", "labels": HIGH_LABEL},
        ]
    ]
)


def fake(
    thread: Sequence[str] = (world.PLAN_OK, world.review()),
    broken: bool = False,
    runs: Mapping[str, str] | None = None,
) -> Writing:
    """A ``gh`` that answers from a table.

    Args:
        thread: the comments of PR 3.
        broken: answer every call with text that is not JSON.
        runs: answers that replace these, and the workflow runs, by path.

    Returns:
        The runner.
    """
    answers = {
        "pulls?state=open": json.dumps([[{"number": 3}]]),
        "issues?state=open": ISSUES,
        "pulls/3/files": world.files("a"),
        "issues/3/comments": world.comments(*thread),
        "check-runs": world.checks(*world.GREEN),
        "issues/7": one_issue(7, "T", "x"),
        "issues/8": one_issue(8, "U"),
        "pulls/3": world.pull(),
        **(runs or {}),
    }
    return Answering(inner=Table(answers=answers, broken=broken))


class Main(Protocol):
    """The entry point of the command line, as ``cli.main`` is."""

    def __call__(
        self,
        argv: Sequence[str],
        call: hub.Runner,
        git: hub.Runner,
        ambient: ambients.Ambient,
    ) -> int:
        """Run a command.

        Args:
            argv: the arguments.
            call: runs ``gh``.
            git: runs ``git``.
            ambient: what the process knows besides GitHub and git.

        Returns:
            The exit status.
        """


# The time every command run here reads, never the wall clock's: after every
# fixture, so what waits is read as it is today (keyword: one-parse).
READ_AT = datetime.datetime.fromisoformat("2026-12-18T12:00:00+00:00")


def clocked(now: datetime.datetime = READ_AT) -> ambients.Ambient:
    """What a command run by a test knows besides GitHub and git: a fixed time.

    Args:
        now: the time it reads.

    Returns:
        The ambient, its shell printing nothing.
    """
    return ambients.Ambient(shell=lambda text: "", now=lambda: now)


def run(
    main: Main,
    *argv: str,
    call: hub.Runner | None = None,
    git: hub.Runner | None = None,
    ambient: ambients.Ambient | None = None,
) -> tuple[int, str]:
    """Run a command with the runners faked.

    Args:
        main: the entry point of the command line.
        *argv: the command line.
        call: the fake ``gh``.
        git: the fake ``git``.
        ambient: what the command knows besides GitHub and git, ``clocked()`` unless
            given.

    Returns:
        The exit status and what it printed.
    """
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(list(argv), call or fake(), git or fake(), ambient or clocked())
    return code, out.getvalue()


def run_next(main: Main, call: hub.Runner) -> tuple[int, str]:
    """Run ``next`` over the repository ``o/r`` with ``gh`` faked.

    Args:
        main: the entry point of the command line.
        call: the fake ``gh``.

    Returns:
        The exit status and what it printed.
    """
    return run(main, "next", "--repo", "o/r", call=call)


PENDING = world.checks(("ci", "in_progress", None))


NOW = datetime.datetime(2026, 12, 9, 12, 0, tzinfo=datetime.UTC)


def ago(hours: float) -> str:
    """Say a time before the clock the commands read.

    Args:
        hours: how long before.

    Returns:
        An ISO 8601 time.
    """
    return (NOW - datetime.timedelta(hours=hours)).isoformat()


def issues(*rows: Mapping[str, object]) -> str:
    """Make the open issues answer.

    Args:
        *rows: the issues and PRs.

    Returns:
        The slurped text.
    """
    return json.dumps([list(rows)])


def pull_row(updated: str) -> Mapping[str, object]:
    """Make the row PR 3 has in the open issues answer.

    Args:
        updated: when it last changed.

    Returns:
        The row.
    """
    return {
        "number": 3,
        "state": "open",
        "pull_request": {},
        "updated_at": updated,
        "created_at": ago(200),
    }


def answers(pull: str, listed: str = "[]", checks: str = "") -> Mapping[str, str]:
    """Make what the repository answers differently for PR 3.

    Args:
        pull: the PR.
        listed: the open issues answer.
        checks: the check runs, the green ones by default.

    Returns:
        The answers by the path they are asked for.
    """
    return {
        "check-runs": checks or world.checks(*world.GREEN),
        "issues?state=open": listed,
        "pulls/3": pull,
    }


def queued(
    pull: str, hours: float, *rows: Mapping[str, object], checks: str = ""
) -> Mapping[str, str]:
    """Make what the repository answers when PR 3 changed some hours ago.

    Args:
        pull: the PR.
        hours: how long ago the PR changed.
        *rows: other open issues.
        checks: the check runs, the green ones by default.

    Returns:
        The answers by the path they are asked for.
    """
    return answers(pull, issues(pull_row(ago(hours)), *rows), checks)


RELOCK_BRANCH = "relock/2026-12-08"
RELOCK = "The daily relock (bats-lang/repository-prototype#269)."


def relock_pull() -> str:
    """Make the daily relock's PR 3, green.

    Returns:
        The PR.
    """
    head = {"sha": world.HEAD, "ref": RELOCK_BRANCH, "repo": {"full_name": "o/r"}}
    return world.pull(body=RELOCK, head=head, labels=[])
