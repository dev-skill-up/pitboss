"""A faked ``gh`` and a command run against it, for the command-line tests."""

import contextlib
import io
import json
from collections.abc import Callable, Mapping, Sequence

from pitboss import hub

from . import world
from .doubles import Landing, Table, Writing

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
    lands: bool = True,
    runs: Mapping[str, str] | None = None,
) -> Writing:
    """A ``gh`` that answers from a table.

    Args:
        thread: the comments of PR 3.
        broken: answer every call with text that is not JSON.
        lands: whether GitHub shows a write once it is made.
        runs: the answers for the workflow runs of the repository, by path.

    Returns:
        The runner.
    """
    answers = {
        **(runs or {}),
        "pulls?state=open": json.dumps([[{"number": 3}]]),
        "issues?state=open": ISSUES,
        "pulls/3/files": world.files("a"),
        "issues/3/comments": world.comments(*thread),
        "check-runs": world.checks(*world.GREEN),
        "issues/7": one_issue(7, "T", "x"),
        "issues/8": one_issue(8, "U"),
        "pulls/3": world.pull(),
    }
    return Landing(inner=Table(answers=answers, broken=broken), lands=lands)


Main = Callable[[list[str], hub.Runner, hub.Runner], int]


def run(
    main: Main,
    *argv: str,
    call: hub.Runner | None = None,
    git: hub.Runner | None = None,
) -> tuple[int, str]:
    """Run a command with the runners faked.

    Args:
        main: the entry point of the command line.
        *argv: the command line.
        call: the fake ``gh``.
        git: the fake ``git``.

    Returns:
        The exit status and what it printed.
    """
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(list(argv), call or fake(), git or fake())
    return code, out.getvalue()
