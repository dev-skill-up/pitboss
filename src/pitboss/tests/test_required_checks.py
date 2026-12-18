"""A required check with no run at the head is RECHECK_MISSING (pitboss#595).

The rules of the base branch name the checks a merge requires; a required check
that has no check run and no status at the head is read as missing, not as
running, and not as green. quire#1239 and quire#1348 are as GitHub answered them
on 2026-12-09 (``real.py``), with the fields of the PR that changed since set to
what the ticket recorded at the time: open, not merged, and for quire#1239
auto-merge armed and ``mergeable_state`` blocked.
"""

import contextlib
import io
import json
import unittest
from collections.abc import Mapping, Sequence

from pitboss import cli, hub

from .cliworld import run
from .doubles import Answering, Table
from .patterns import has, same
from .real import PullAnswers, first_row, read_answers

QUIRE_1239 = read_answers("bats-lang/quire", 1239)
QUIRE_1348 = read_answers("bats-lang/quire", 1348)
OPEN: Mapping[str, object] = {"state": "open", "merged": False, "merged_at": None}
# quire#1239 at 2026-12-02T03:2xZ: auto-merge armed, blocked by the missing check.
ARMED: Mapping[str, object] = {
    **OPEN,
    "auto_merge": {"merge_method": "merge", "enabled_by": {"login": "moshez"}},
    "mergeable_state": "blocked",
}
# quire#1348 at 2026-12-06T08:05Z: auto-merge was enabled at 08:07Z.
CLEAN: Mapping[str, object] = {**OPEN, "auto_merge": None, "mergeable_state": "clean"}


def running(pr: PullAnswers, name: str) -> str:
    """The check runs of a real PR's head, one of them running.

    Args:
        pr: the PR.
        name: the check that runs.

    Returns:
        The slurped answer.
    """
    rows = first_row(pr, "check-runs")["check_runs"]
    assert isinstance(rows, list)
    return json.dumps([{"check_runs": [set_running(row, name) for row in rows]}])


def set_running(row: Mapping[str, object], name: str) -> Mapping[str, object]:
    """A check run, set running when it is of a check.

    Args:
        row: the check run.
        name: the check that runs.

    Returns:
        The run.
    """
    still = {"status": "in_progress", "conclusion": None}
    return {**row, **still} if row["name"] == name else row


def gh(pr: PullAnswers, pull: Mapping[str, object], checks: str) -> hub.Runner:
    """A ``gh`` that answers as GitHub did for a real PR.

    Args:
        pr: the PR.
        pull: the fields of the PR to set.
        checks: the check runs of its head.

    Returns:
        The runner.
    """
    changed = {**first_row(pr, "pull"), **pull}
    answers = {
        **kept(pr),
        "check-runs": checks,
        f"pulls/{pr.number}": json.dumps([changed]),
    }
    return Answering(inner=Table(answers=answers))


def kept(pr: PullAnswers) -> Mapping[str, str]:
    """The answers kept of a real PR, by the part of the path each answers.

    Args:
        pr: the PR.

    Returns:
        The answers, the open PRs being that one alone.
    """
    n = pr.number
    return {
        "pulls?state=open": json.dumps([[{"number": n}]]),
        "issues?state=open": json.dumps([[]]),
        f"pulls/{n}/files": pr.answers["files"],
        f"issues/{n}/comments": pr.answers["comments"],
        **{f"issues/{k}": v for k, v in pr.tickets.items()},
        "/status": pr.answers["status"],
        "rules/branches": pr.answers["rules"],
        "matching-refs": pr.answers["queue"],
    }


def said(command: str, pr: PullAnswers, call: hub.Runner) -> str:
    """Run a command of pitboss on a real PR.

    Args:
        command: ``next`` or ``check-ready``.
        pr: the PR.
        call: its ``gh``.

    Returns:
        What it printed.
    """
    with contextlib.redirect_stderr(io.StringIO()):
        _, out = run(cli.main, command, pr.repo, str(pr.number), call=call)
    return out


def tags(out: str) -> Sequence[str]:
    """Read the state a line of ``check-ready`` names.

    Args:
        out: what it printed.

    Returns:
        The state.
    """
    return [line.split(": ")[1].split(" ->")[0] for line in out.splitlines()]


def quire_1239() -> hub.Runner:
    """quire#1239's ``gh``, as the ticket recorded it.

    Returns:
        The runner.
    """
    return gh(QUIRE_1239, ARMED, QUIRE_1239.answers["check-runs"])


class TestQuire1239(unittest.TestCase):
    """quire#1239: the required check-ready had no run at the head."""

    def test_next_says_the_check_is_missing(self) -> None:
        """``next`` names the missing check; it does not wait for the queue."""
        _, out = run(cli.main, "next", "--repo", QUIRE_1239.repo, call=quire_1239())
        has(
            out, "WAIT: PR #1239: no run at the head of the required checks check-ready"
        )
        same("wait for the queue" in out, False)

    def test_check_ready_says_the_check_is_missing(self) -> None:
        """``check-ready`` reports the check with no run, not one pending.

        Its line is ``act``'s (keyword: one-parse): it waited past its time.
        """
        out = said("check-ready", QUIRE_1239, quire_1239())
        same(tags(out), ["OVERDUE"])
        has(out, "no run at the head of the required checks check-ready; it waited")


class TestQuire1348(unittest.TestCase):
    """quire#1348: every check of its rules green; text-lint left no status."""

    def test_check_ready_says_queueable(self) -> None:
        """``check-ready`` reads the green checks: QUEUEABLE, not CHECKS_PENDING."""
        call = gh(QUIRE_1348, CLEAN, QUIRE_1348.answers["check-runs"])
        same(tags(said("check-ready", QUIRE_1348, call)), ["QUEUEABLE"])

    def test_a_pending_check_is_named(self) -> None:
        """While android / smoke-test (146007386467) runs, the line names it."""
        checks = running(QUIRE_1348, "android / smoke-test")
        out = said("check-ready", QUIRE_1348, gh(QUIRE_1348, CLEAN, checks))
        same(tags(out), ["OVERDUE"])
        has(out, "wait for the checks")
        has(out, "android / smoke-test")
