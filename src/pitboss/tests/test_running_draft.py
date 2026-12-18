"""A draft whose head has a check still running waits for it (pitboss#604).

bats-lang/bats#697 is as GitHub answered it on 2026-12-09 (``real.py``; each file's
patch left out, the parser reads its name), with what changed since set to what
the ticket recorded on 2026-12-03 at 06:37Z: open and a draft at the head
9b518033, the comments posted before then, and the head's check runs as they were
at that moment (the runs that started later left out, the runs that ended later
still running). Its Plan has no check and the ruling's steps are done, so the
next step was the plan check; it is the run of the head instead.
"""

import contextlib
import dataclasses
import io
import json
import unittest
from collections.abc import Mapping, Sequence

from pitboss import cli, hub
from .readyworld import viewed
from .views import View
from pitboss.kinds import Tag

from .cliworld import fake, run
from .doubles import Writing
from . import patterns as pat
from .patterns import same, typed
from .real import PullAnswers, Row, first_page, first_row, read_answers

BATS_697 = read_answers("bats-lang/bats", 697)
HEAD = "9b518033925d989343be9ebfe75ead4cbf2a6b74"
SEEN = "2026-12-03T06:37:31Z"
RUNNING = ["build", "fixtures (shard 1)", "fixtures (shard 2)"]
RUNNING += ["fixtures (shard 3)", "fixtures (shard 4)"]


def check_rows(pr: PullAnswers) -> Sequence[Row]:
    """The check runs of the head, as GitHub answers them now.

    Args:
        pr: the PR.

    Returns:
        The runs.
    """
    rows = first_row(pr, "check-runs")["check_runs"]
    assert isinstance(rows, list)
    return rows


def as_seen(row: Row) -> Mapping[str, object]:
    """A check run as it was when the ticket saw it.

    Args:
        row: the check run as GitHub answers it now.

    Returns:
        The run, still running when it ended after then.
    """
    still = {"status": "in_progress", "conclusion": None, "completed_at": None}
    return row if str(row["completed_at"]) < SEEN else {**row, **still}


def answer(rows: Sequence[Mapping[str, object]]) -> str:
    """The slurped answer of some check runs.

    Args:
        rows: the runs.

    Returns:
        The answer.
    """
    return json.dumps([{"check_runs": list(rows)}])


def checks_seen() -> str:
    """The check runs of the head when the ticket saw it.

    Returns:
        The answer, less the runs that had not started.
    """
    rows = check_rows(BATS_697)
    return answer([as_seen(r) for r in rows if str(r["started_at"]) < SEEN])


def all_green() -> str:
    """The check runs of the head, each of them green.

    Returns:
        The answer.
    """
    green = {"status": "completed", "conclusion": "success"}
    return answer([{**r, **green} for r in check_rows(BATS_697)])


def pull_seen(draft: bool) -> str:
    """The PR as the ticket saw it: open at the head 9b518033.

    Args:
        draft: whether it is a draft, as it was.

    Returns:
        The slurped answer.
    """
    pull = first_row(BATS_697, "pull")
    head = pull["head"]
    assert isinstance(head, dict)
    then = {
        **pull,
        "state": "open",
        "merged": False,
        "merged_at": None,
        "closed_at": None,
        "draft": draft,
        "mergeable_state": "draft" if draft else "blocked",
        "head": {**head, "sha": HEAD},
    }
    return json.dumps([then])


def comments_seen(*more: Row) -> str:
    """The comments posted before the ticket saw the PR.

    Args:
        *more: comments posted after them.

    Returns:
        The slurped answer.
    """
    rows = first_page(BATS_697, "comments")
    return json.dumps([[*(c for c in rows if str(c["created_at"]) < SEEN), *more]])


def refusal() -> Row:
    """A plan check that refuses the Plan as it is, made of bats#697's first.

    Returns:
        The comment, posted after the ruling and before the ticket saw the PR.
    """
    first = first_page(BATS_697, "comments")[0]
    body = "Plan check\nPlan check: refused\nPlan-digest: 718beedbf5bdd7b8\n\nNo row."
    return {**first, "id": 1, "body": body, "created_at": "2026-12-03T06:30:00Z"}


# The answers kept as GitHub gave them, by the part of the path each answers.
KEPT = {
    "pulls/697/files": "files",
    "rules/branches": "rules",
    "matching-refs": "queue",
}


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Then:
    """What of bats#697 a test sets.

    Attributes:
        checks: the check runs of its head.
        statuses: the commit statuses of its head.
        draft: whether it is a draft.
        comments: the comments of the PR.
    """

    checks: str
    statuses: str = BATS_697.answers["status"]
    draft: bool = True
    comments: str = comments_seen()


def bats_697(then: Then) -> Writing:
    """bats#697's ``gh`` as the ticket recorded it.

    Args:
        then: what the test sets.

    Returns:
        The runner.
    """
    kept = {path: BATS_697.answers[name] for path, name in KEPT.items()}
    open_items = {"pulls?state=open": f"[{pull_seen(then.draft)}]"}
    seen = {
        "issues/697/comments": then.comments,
        "issues/562": BATS_697.tickets[562],
        "check-runs": then.checks,
        "/status": then.statuses,
        "pulls/697": pull_seen(then.draft),
    }
    return fake(thread=(), runs={**open_items, **kept, **seen})


def state_of(then: Then, sight: View = View.ACT) -> object:
    """bats#697 read as the edge reads it.

    Args:
        then: what the test sets.
        sight: what of it is looked at.

    Returns:
        Its state.
    """
    texts = hub.fetch(bats_697(then), "bats-lang/bats", 697)
    return viewed(texts, "bats-lang/bats", 697, sight)


RUN = Then(checks=checks_seen())
GREEN = Then(checks=all_green())
GATE = pat.slurp_statuses(pat.status_row("adversarial-review", "pending"))


class TestBats697(unittest.TestCase):
    """bats#697: a draft, its head's run in progress, its Plan unchecked."""

    def test_it_waits_for_the_run(self) -> None:
        """Its state is the run of the head, not the plan check."""
        typed(state_of(RUN), Tag.DRAFT_CHECKS_PENDING)

    def test_it_names_the_running_checks(self) -> None:
        """The state names the checks still running."""
        same(sorted(getattr(state_of(RUN), "pending", [])), RUNNING)

    def test_next_says_wait(self) -> None:
        """``pitboss next`` prints a wait for the checks, not the plan check."""
        with contextlib.redirect_stderr(io.StringIO()):
            said = run(cli.main, "next", "--repo", "bats-lang/bats", call=bats_697(RUN))
        wait = "WAIT: PR #697: wait for the checks of the draft before its plan check"
        same(sum(wait in line for line in said[1].splitlines()), 1)

    def test_once_the_run_ended_green_it_is_plan_checked(self) -> None:
        """Every check green: the plan check comes next, as before."""
        typed(state_of(GREEN), Tag.PLAN_UNCHECKED)


class TestWhatIsWaitedFor(unittest.TestCase):
    """Only a draft's own running checks hold its plan check."""

    def test_the_gate_is_not_waited_for(self) -> None:
        """A pending gate status is ended by a review, after the plan check."""
        typed(state_of(dataclasses.replace(GREEN, statuses=GATE)), Tag.PLAN_UNCHECKED)

    def test_the_gate_is_not_named(self) -> None:
        """With checks running and the gate pending, the checks alone are named."""
        found = state_of(dataclasses.replace(RUN, statuses=GATE))
        same(sorted(getattr(found, "pending", [])), RUNNING)

    def test_a_ready_pr_is_plan_checked(self) -> None:
        """Out of draft, its plan check is what check-ready reads: no wait."""
        typed(state_of(dataclasses.replace(RUN, draft=False)), Tag.PLAN_UNCHECKED)

    def test_check_ready_does_not_wait(self) -> None:
        """Read without its CI, as check-ready reads it: the plan check."""
        typed(state_of(RUN, View.VERDICT), Tag.PLAN_UNCHECKED)


class TestRefusedPlan(unittest.TestCase):
    """A draft whose Plan the newest plan check refused waits for its run too."""

    def test_it_waits_for_the_run(self) -> None:
        """Its checks running: the run, not the plan check again."""
        refused = dataclasses.replace(RUN, comments=comments_seen(refusal()))
        typed(state_of(refused), Tag.DRAFT_CHECKS_PENDING)

    def test_once_the_run_ended_green_it_is_plan_checked_again(self) -> None:
        """Every check green: the refused Plan is checked again, as before."""
        refused = dataclasses.replace(GREEN, comments=comments_seen(refusal()))
        typed(state_of(refused), Tag.PLAN_REFUSED)
