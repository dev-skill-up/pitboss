"""``act`` and ``check-ready`` print one line for every state (keyword: one-parse).

pitboss#728 and #730: each command parsed a PR its own way, ``act`` everything read
and ``check-ready`` without CI, so for the same answers they named two states and
two actions (bats-lang/quire#1492 and #1505: CHECK_RED -> PUSH in ``act``,
DRAFT_NEEDS_E2E -> DISPATCH in ``check-ready``). Here every tag the parser gives is
read by both, with the gates ``act`` reads, and the line ``check-ready`` prints is
the one ``act``'s state is printed as.
"""

import argparse
import contextlib
import dataclasses
import io
import json
import unittest
from collections.abc import Callable, Mapping, Sequence

from hamcrest import assert_that, equal_to

from pitboss import (
    briefs,
    census,
    cli,
    handles,
    machine,
    parse,
    pressing,
    ready,
    runner,
)
from pitboss import kinds
from pitboss import states as s
from pitboss.kinds import Tag
from pitboss.seen import Gates, Texts

from . import doubles, noted, shapes, world
from . import patterns as pat
from .doubles import Table
from .real import recorded
from .workflow_answers import BACKLOG, NOW

REPO = "o/r"
Changed = Callable[[Texts], Texts]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Case:
    """The answers of one PR and of its repository's runners.

    Attributes:
        over: what ``shapes.pull_of`` takes of the PR, a review's fields included.
        changed: what is changed of the texts it builds.
        runs: the answers for the runners, by part of the path.
    """

    over: Mapping[str, object] = dataclasses.field(default_factory=dict)
    changed: Changed = lambda texts: texts
    runs: Mapping[str, str] = dataclasses.field(default_factory=dict)


def texts_of(case: Case) -> Texts:
    """Build the texts of a case's PR.

    Args:
        case: the case.

    Returns:
        The texts, each failed run with its note.
    """
    fields = dict(case.over)
    thread = fields.get("thread")
    if isinstance(thread, Sequence):
        fields["thread"] = [
            shapes.comment_of(each)
            for each in thread
            if isinstance(each, str | Mapping)
        ]
    return case.changed(world.pull_texts(**fields))


def gh_of(case: Case) -> runner.Runner:
    """A ``gh`` that answers the runners of a case's repository.

    Args:
        case: the case.

    Returns:
        The runner.
    """
    return Table(answers=case.runs)


def act_line(case: Case) -> str:
    """Say the line of the state ``act`` reads, with the gates it reads.

    Args:
        case: the case.

    Returns:
        The census line and the brief of the state.
    """
    state = act_state(case)
    return f"{census.line(REPO, state)}: {briefs.brief(state)}"


def check_ready_line(case: Case) -> str:
    """Run ``check-ready`` on a case, its read given the case's texts.

    The read is the one the command line gives the command, so what is checked is
    what ``check-ready`` reads of the texts, with the gates it reads them with.

    Args:
        case: the case.

    Returns:
        The line it printed.
    """
    given = cli.COMMANDS["check-ready"]
    read = getattr(given, "args")[0]
    texts = texts_of(case)

    options = argparse.Namespace(repo=REPO, pr=3, hold=False, now=lambda: NOW)
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        ready.check_ready_command(
            lambda fetched, repo, number, gates: read(texts, repo, number, gates),
            options,
            gh_of(case),
            gh_of(case),
        )
    return out.getvalue().rstrip("\n")


def act_state(case: Case) -> s.PullState | kinds.Unparseable:
    """Read a case as ``act`` reads it, with the gates its runners make.

    Args:
        case: the case.

    Returns:
        The state.
    """
    gates = pressing.of_repo(gh_of(case), REPO, NOW, False).gates
    return parse.pull(texts_of(case), REPO, 3, gates)


def status(context: str, state: str, said: str = "") -> str:
    """One commit status of the head, written after the comments.

    Args:
        context: its context.
        state: what it says.
        said: its description.

    Returns:
        The slurped answer.
    """
    row = pat.status_row(context, state, description=said, updated_at=LATE)
    return pat.slurp_statuses(row)


def own_run(started: str) -> str:
    """The check runs of a head: one green, and a failed ``check-ready``.

    Args:
        started: when the run of ``check-ready`` started.

    Returns:
        The slurped answer.
    """
    green = ("ci", "completed", "success")
    runs = json.loads(world.checks(green, ("check-ready", "completed", "failure")))
    runs[0]["check_runs"][1]["started_at"] = started
    return json.dumps(runs)


def finished(at: str) -> str:
    """One green check run of the head, finished after the statuses were written.

    Args:
        at: when it finished.

    Returns:
        The slurped answer.
    """
    runs = json.loads(world.checks(("ci", "completed", "success")))
    runs[0]["check_runs"][0]["completed_at"] = at
    return json.dumps(runs)


def blocked(texts: Texts) -> Texts:
    """Make a PR wait for an open ticket.

    Args:
        texts: its texts.

    Returns:
        The same, its body's ticket open.
    """
    open_ticket = json.dumps([{"number": 1, "state": "open", "body": "x"}])
    return dataclasses.replace(texts, blockers=[(BLOCKER, open_ticket)])


def unread(texts: Texts) -> Texts:
    """Make a PR wait for a ticket ``gh`` refused to read.

    Args:
        texts: its texts.

    Returns:
        The same, the read refused.
    """
    path = "repos/o/r/issues/12"
    said = runner.get(lambda args: doubles.fail(1, REFUSED), path)
    return dataclasses.replace(texts, blockers=[(BLOCKER, said)])


def unsecreted(texts: Texts) -> Texts:
    """Give a failed check of a Dependabot PR a line naming a secret it lacks.

    Args:
        texts: its texts.

    Returns:
        The same, the failed run's note saying so.
    """
    lines = ("Process completed.", "No KEYSTORE_BASE64 secret, and it is needed")
    said = json.dumps([[{"message": line} for line in lines]])
    note = handles.Note(
        check="canonical-files", text=said, job=noted.FIRST, log=noted.FAILED_LOG
    )
    return noted.noted_as(texts, [note])


REFUSED = "gh: GitHub access to this repository is not enabled. (HTTP 403)"
LATE = "2026-11-29T22:00:00Z"  # after the comments the tests write
BLOCKER = handles.Ref(repo="o/r", number=12)
WAITING = "Opus note\n\nThis cannot be worked on until #12."
QUEUE = pat.rules_of("deletion", "merge_queue")
GATED = pat.requiring("adversarial-review")
REQUIRING = pat.requiring("build")
CHANGES = {"execution": "changes needed"}
STEPS = f"Opus ruling at head {world.HEAD}.\nRuling: do these steps"
DONE = f"Ruling steps done at head {world.HEAD}."
RELOCK = {
    "head": {
        "sha": world.HEAD,
        "ref": "relock/2026-12-18",
        "repo": {"full_name": REPO},
    },
    "body": "The daily relock\n",
    "thread": [],
}
RED = [("ci", "completed", "failure")]
RUNNING = [("ci", "in_progress", None)]
CROSSED = world.seen(
    "canonical-files",
    world.commits(world.BEFORE),
    world.tree("tools/pin-audit/allowlist.txt"),
    world.tree(),
)
DRAFT = {"draft": True}
EDITED = world.review(digest="ab12")  # a review of another Plan
E2E = {"draft": True, "changed": ["e2e/a.spec"]}
# One PR for each tag the parser gives (keyword: one-parse), and the conditions
# under which the two commands read a PR differently before pitboss#730.
CASES: Sequence[tuple[Tag, Case]] = [
    (Tag.BLOCKED, Case(over={"thread": [world.PLAN_OK, WAITING]}, changed=blocked)),
    (Tag.UNREAD, Case(over={"thread": [world.PLAN_OK, WAITING]}, changed=unread)),
    (Tag.RULING_STEPS, Case(over={"thread": [world.PLAN_OK, CHANGES, CHANGES, STEPS]})),
    (
        Tag.RULING_OWNER,
        Case(over={"thread": ["Opus ruling\nRuling: escalate to the owner"]}),
    ),
    (Tag.NO_SECTIONS, Case(over={"body": "## Plan\nx\n"})),
    (Tag.CONFLICT, Case(over={"mergeable_state": "dirty"})),
    (Tag.BEHIND, Case(over={"mergeable_state": "behind"})),
    (Tag.CROSS_REPO, Case(over={"checks": world.failed(), "learned": [CROSSED]})),
    (
        Tag.NO_SECRETS,
        Case(
            over={"checks": world.failed(), "user": {"login": "dependabot[bot]"}},
            changed=unsecreted,
        ),
    ),
    (Tag.CHECK_RED, Case(over={"run": RED})),
    (Tag.CHECK_RED, Case(over={"run": RED, "thread": []})),
    (Tag.CHECK_RED, Case(over={"checks": own_run(LATE)})),
    (
        Tag.BODY_REFUSED,
        Case(
            over={"statuses": status("text-lint", "failure", "PR body: no Fixes line")}
        ),
    ),
    (
        Tag.OUTDATED,
        Case(
            over={
                "checks": finished(LATE),
                "statuses": status("guidelines-lint", "failure").replace(
                    LATE, world.WRITTEN
                ),
            }
        ),
    ),
    (
        Tag.REVIEW_REFUSED,
        Case(over={"statuses": status("guidelines-lint", "failure", "review: no")}),
    ),
    (
        Tag.DRAFT_REVIEW_REFUSED,
        Case(
            over={
                **DRAFT,
                "statuses": status("guidelines-lint", "failure", "review: no"),
            }
        ),
    ),
    (Tag.PLAN_UNCHECKED, Case(over={"thread": []})),
    (Tag.PLAN_REFUSED, Case(over={"thread": [world.PLAN_NO]})),
    (Tag.DRAFT_CHECKS_PENDING, Case(over={**DRAFT, "thread": [], "run": RUNNING})),
    (Tag.UNREVIEWED, Case(over={"thread": [world.PLAN_OK]})),
    (Tag.DRAFT_UNREVIEWED, Case(over={**DRAFT, "thread": [world.PLAN_OK]})),
    (
        Tag.PLAN_EDITED,
        Case(over={"thread": [world.PLAN_OK, EDITED]}),
    ),
    (
        Tag.DRAFT_PLAN_EDITED,
        Case(over={**DRAFT, "thread": [world.PLAN_OK, EDITED]}),
    ),
    (Tag.REJECTED, Case(over={"thread": [world.PLAN_OK, CHANGES]})),
    (Tag.REJECTED_AGAIN, Case(over={"thread": [world.PLAN_OK, CHANGES, CHANGES]})),
    (
        Tag.REJECTED_AFTER_RULING,
        Case(
            over={
                "thread": [
                    world.PLAN_OK,
                    CHANGES,
                    CHANGES,
                    STEPS,
                    DONE,
                    world.PLAN_OK,
                    CHANGES,
                ]
            }
        ),
    ),
    (Tag.DRAFT_NEEDS_E2E, Case(over=E2E)),
    (Tag.CHECK_RED, Case(over={**E2E, "run": RED})),
    (Tag.DRAFT_APPROVED, Case(over=DRAFT)),
    (
        Tag.UNGATED,
        Case(
            over={"rules": GATED, "statuses": status("adversarial-review", "pending")}
        ),
    ),
    (Tag.HELD, Case(over={"labels": [{"name": "hold"}]})),
    (Tag.HELD, Case(runs=BACKLOG)),
    (Tag.RELOCK, Case(over=RELOCK)),
    (Tag.RELOCK_QUEUEABLE, Case(over={**RELOCK, "rules": QUEUE})),
    (
        Tag.RELOCK_UNGATED,
        Case(
            over={
                **RELOCK,
                "rules": GATED,
                "statuses": status("adversarial-review", "pending"),
            }
        ),
    ),
    (Tag.RELOCK_RED, Case(over={**RELOCK, "run": RED})),
    (Tag.CHECKS_PENDING, Case(over={"run": RUNNING})),
    (Tag.RECHECK_MISSING, Case(over={"rules": REQUIRING})),
    (Tag.RECHECK_READY, Case(over={"checks": own_run(world.STARTED)})),
    (Tag.MERGEABLE, Case()),
    (Tag.QUEUEABLE, Case(over={"rules": QUEUE})),
    (Tag.QUEUED, Case(over={"rules": QUEUE, "auto_merge": {"merge_method": "MERGE"}})),
    (Tag.UNPARSEABLE, Case(over={"mergeable_state": "weird"})),
]


class TestEveryTag(unittest.TestCase):
    """Each tag the parser gives is read by both commands as one state."""

    def test_every_tag_has_a_case(self) -> None:
        """The cases name every tag the machine has a merge rule for."""
        assert_that(
            sorted(tag.name for tag in machine.MERGE_READY),
            equal_to(sorted({tag.name for tag, _ in CASES})),
        )

    def test_each_case_is_its_tag(self) -> None:
        """Read as ``act`` reads it, each case is the state it is listed for."""
        assert_that(
            [(tag, act_state(case).tag) for tag, case in CASES],
            equal_to([(tag, tag) for tag, _ in CASES]),
        )

    def test_check_ready_prints_the_line_of_act_s_state(self) -> None:
        """For each case, ``check-ready`` names the state and action ``act`` reads."""
        found = [(tag.name, check_ready_line(case)) for tag, case in CASES]
        assert_that(
            found, equal_to([(tag.name, act_line(case)) for tag, case in CASES])
        )


QUIRE = "bats-lang/quire"
ANSWERS = recorded(QUIRE, 1505)


def answered(args: Sequence[str]) -> str:
    """Answer a call of ``gh`` as GitHub answered it for quire#1505.

    The runners were not read with it: none waits for one.

    Args:
        args: the arguments of ``gh``; the last is the path.

    Returns:
        The recorded answer of the path, and no run of the runners.
    """
    path = args[-1]
    return "[]" if "actions/runs?status=" in path else ANSWERS[path]


class TestQuire1505(unittest.TestCase):
    """bats-lang/quire#1505, as GitHub answered every read on 2026-12-18T21:01Z.

    A draft approved for its e2e run, no run dispatched at its head, whose
    ``canonical-files`` run (50377889530) failed when its runner could not reach
    github.com. ``act`` read it as ``CHECK_RED`` and pushed; ``check-ready`` read it
    as ``DRAFT_NEEDS_E2E`` and printed ``DISPATCH`` (pitboss#730).
    """

    def test_act_and_check_ready_print_one_line(self) -> None:
        """``check-ready`` prints the state and action ``act`` reads."""
        gates = pressing.of_repo(answered, QUIRE, NOW, False).gates
        state = cli.watched_pull(answered, QUIRE, 1505, gates)
        options = argparse.Namespace(repo=QUIRE, pr=1505, hold=False, now=lambda: NOW)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            ready.check_ready_command(
                getattr(cli.COMMANDS["check-ready"], "args")[0],
                options,
                answered,
                answered,
            )
        assert_that(
            out.getvalue(),
            equal_to(f"{census.line(QUIRE, state)}: {briefs.brief(state)}\n"),
        )
