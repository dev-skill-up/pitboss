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
import io
import unittest
from collections.abc import Mapping, Sequence

from hamcrest import assert_that, equal_to

from pitboss import briefs, census, cli, machine, parse, pressing, ready
from pitboss.kinds import Tag
from pitboss.seen import Texts

from . import patterns as pat
from . import shapes, world
from . import oneparseworld as opw
from .real import recorded
from .workflow_answers import BACKLOG, NOW


def texts_of(case: opw.Case) -> Texts:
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


def act_state(case: opw.Case) -> parse.Found:
    """Read a case as ``act`` reads it, with the gates its runners make.

    Args:
        case: the case.

    Returns:
        The state.
    """
    gates = pressing.of_repo(opw.gh_of(case), opw.REPO, NOW, False).gates
    return parse.pull(texts_of(case), opw.REPO, 3, gates)


def act_line(case: opw.Case) -> str:
    """Say the line of the state ``act`` reads, with the gates it reads.

    Args:
        case: the case.

    Returns:
        The census line and the brief of the state.
    """
    state = act_state(case)
    return f"{census.line(opw.REPO, state)}: {briefs.brief(state)}"


def reader_of(texts: Texts) -> ready.Reader:
    """The reader the command line gives ``check-ready``, given texts to read.

    Args:
        texts: what it reads instead of fetching.

    Returns:
        The reader.
    """
    given = getattr(cli.COMMANDS["check-ready"], "args")[0]
    return ready.Reader(
        read=lambda fetched, repo, number, gates: given.read(
            texts, repo, number, gates
        ),
        gated=given.gated,
    )


def check_ready(case: opw.Case) -> tuple[int, str]:
    """Run ``check-ready`` on a case, its read given the case's texts.

    The read is the one the command line gives the command, so what is checked is
    what ``check-ready`` reads of the texts, with the gates it reads them with.

    Args:
        case: the case.

    Returns:
        Its exit status, and the line it printed.
    """
    reader = reader_of(texts_of(case))
    options = argparse.Namespace(repo=opw.REPO, pr=3, hold=False, now=lambda: NOW)
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
        code = ready.check_ready_command(
            reader,
            options,
            opw.gh_of(case),
            opw.gh_of(case),
        )
    return code, out.getvalue().rstrip("\n")


def status(context: str, state: str, said: str = "") -> str:
    """One commit status of the head, written after the comments.

    Args:
        context: its context.
        state: what it says.
        said: its description.

    Returns:
        The slurped answer.
    """
    row = pat.status_row(context, state, description=said, updated_at=opw.LATE)
    return pat.slurp_statuses(row)


RED_REVIEWED = opw.Case(over={"run": opw.RED})
RED_UNCHECKED = opw.Case(over={"run": opw.RED, "thread": []})
OWN_FAILED = opw.Case(over={"checks": opw.own_run(opw.LATE)})
LABELLED = opw.Case(over={"labels": [{"name": "hold"}]})
PRESSED = opw.Case(runs=BACKLOG)
BEHIND = opw.Case(over={"mergeable_state": "behind"})
DIRTY = opw.Case(over={"mergeable_state": "dirty"})
WAITED = {"thread": [world.PLAN_OK, opw.WAITING]}
REVIEW_NO = {"statuses": status("guidelines-lint", "failure", "review: no")}
CROSSED = world.seen(
    "canonical-files",
    world.commits(world.BEFORE),
    shapes.tree("tools/pin-audit/allowlist.txt"),
    shapes.tree(),
)
QUEUE = pat.rules_of("deletion", "merge_queue")
GATED = pat.requiring("adversarial-review")
REQUIRING = pat.requiring("build")
# One PR for each tag the parser gives (keyword: one-parse), and the conditions
# under which the two commands read a PR differently before pitboss#730.
CASES: Sequence[tuple[Tag, opw.Case]] = [
    (
        Tag.BLOCKED,
        opw.Case(over=WAITED, changed=opw.blocked),
    ),
    (
        Tag.UNREAD,
        opw.Case(over=WAITED, changed=opw.unread),
    ),
    (
        Tag.RULING_STEPS,
        opw.Case(over={"thread": [world.PLAN_OK, opw.CHANGES, opw.CHANGES, opw.STEPS]}),
    ),
    (
        Tag.RULING_OWNER,
        opw.Case(over={"thread": ["Opus ruling\nRuling: escalate to the owner"]}),
    ),
    (Tag.NO_SECTIONS, opw.Case(over={"body": "## Plan\nx\n"})),
    (Tag.CONFLICT, DIRTY),
    (Tag.BEHIND, BEHIND),
    (Tag.CROSS_REPO, opw.Case(over={"checks": world.failed(), "learned": [CROSSED]})),
    (
        Tag.NO_SECRETS,
        opw.Case(
            over={"checks": world.failed(), "user": {"login": "dependabot[bot]"}},
            changed=opw.unsecreted,
        ),
    ),
    (Tag.CHECK_RED, RED_REVIEWED),
    (Tag.CHECK_RED, RED_UNCHECKED),
    (Tag.CHECK_RED, OWN_FAILED),
    (
        Tag.BODY_REFUSED,
        opw.Case(
            over={"statuses": status("text-lint", "failure", "PR body: no Fixes line")}
        ),
    ),
    (
        Tag.OUTDATED,
        opw.Case(
            over={
                "checks": opw.finished(opw.LATE),
                "statuses": status("guidelines-lint", "failure").replace(
                    opw.LATE, world.WRITTEN
                ),
            }
        ),
    ),
    (
        Tag.REVIEW_REFUSED,
        opw.Case(over=REVIEW_NO),
    ),
    (
        Tag.DRAFT_REVIEW_REFUSED,
        opw.Case(over={**opw.DRAFT, **REVIEW_NO}),
    ),
    (Tag.PLAN_UNCHECKED, opw.Case(over={"thread": []})),
    (Tag.PLAN_REFUSED, opw.Case(over={"thread": [world.PLAN_NO]})),
    (
        Tag.DRAFT_CHECKS_PENDING,
        opw.Case(over={**opw.DRAFT, "thread": [], "run": opw.RUNNING}),
    ),
    (Tag.UNREVIEWED, opw.Case(over=opw.UNREVIEWED)),
    (Tag.DRAFT_UNREVIEWED, opw.Case(over={**opw.DRAFT, "thread": [world.PLAN_OK]})),
    (
        Tag.PLAN_EDITED,
        opw.Case(over={"thread": [world.PLAN_OK, opw.EDITED]}),
    ),
    (
        Tag.DRAFT_PLAN_EDITED,
        opw.Case(over={**opw.DRAFT, "thread": [world.PLAN_OK, opw.EDITED]}),
    ),
    (Tag.REJECTED, opw.Case(over={"thread": [world.PLAN_OK, opw.CHANGES]})),
    (
        Tag.REJECTED_AGAIN,
        opw.Case(over={"thread": [world.PLAN_OK, opw.CHANGES, opw.CHANGES]}),
    ),
    (
        Tag.REJECTED_AFTER_RULING,
        opw.Case(
            over={
                "thread": [
                    world.PLAN_OK,
                    opw.CHANGES,
                    opw.CHANGES,
                    opw.STEPS,
                    opw.DONE,
                    world.PLAN_OK,
                    opw.CHANGES,
                ]
            }
        ),
    ),
    (Tag.DRAFT_NEEDS_E2E, opw.Case(over=opw.E2E)),
    (Tag.CHECK_RED, opw.Case(over={**opw.E2E, "run": opw.RED})),
    (Tag.DRAFT_APPROVED, opw.Case(over=opw.DRAFT)),
    (
        Tag.UNGATED,
        opw.Case(
            over={"rules": GATED, "statuses": status("adversarial-review", "pending")}
        ),
    ),
    (Tag.HELD, LABELLED),
    (Tag.HELD, PRESSED),
    (Tag.RELOCK, opw.Case(over=opw.RELOCK)),
    (Tag.RELOCK_QUEUEABLE, opw.Case(over={**opw.RELOCK, "rules": QUEUE})),
    (
        Tag.RELOCK_UNGATED,
        opw.Case(
            over={
                **opw.RELOCK,
                "rules": GATED,
                "statuses": status("adversarial-review", "pending"),
            }
        ),
    ),
    (Tag.RELOCK_RED, opw.Case(over={**opw.RELOCK, "run": opw.RED})),
    (Tag.CHECKS_PENDING, opw.Case(over={"run": opw.RUNNING})),
    (Tag.RECHECK_MISSING, opw.Case(over={"rules": REQUIRING})),
    (Tag.RECHECK_READY, opw.Case(over={"checks": opw.own_run(world.STARTED)})),
    (Tag.MERGEABLE, opw.Case()),
    (Tag.QUEUEABLE, opw.Case(over={"rules": QUEUE})),
    (
        Tag.QUEUED,
        opw.Case(over={"rules": QUEUE, "auto_merge": {"merge_method": "MERGE"}}),
    ),
    (Tag.UNPARSEABLE, opw.Case(over={"mergeable_state": "weird"})),
]


# What check-ready's exit is keyed on: the PR's own facets, never its CI, the
# runners' pressure or a failed run of check-ready itself (keyword: one-parse).
EXITS: Sequence[tuple[str, opw.Case, int]] = [
    ("reviewed, CI red", RED_REVIEWED, 0),
    (
        "reviewed, its own check-ready failed",
        OWN_FAILED,
        0,
    ),
    ("reviewed, the runners pressed", PRESSED, 0),
    ("reviewed, behind its base", BEHIND, 0),
    (
        "plan-checked, unreviewed, CI red",
        opw.Case(over={"run": opw.RED, **opw.UNREVIEWED}),
        1,
    ),
    ("not plan-checked, CI red", RED_UNCHECKED, 1),
    ("reviewed, held by its label", LABELLED, 1),
    ("reviewed, conflicting", DIRTY, 1),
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
        found = [(tag.name, check_ready(case)[1]) for tag, case in CASES]
        assert_that(
            found, equal_to([(tag.name, act_line(case)) for tag, case in CASES])
        )


class TestTheExit(unittest.TestCase):
    """``check-ready`` exits on the PR's own facets, read from the one parse."""

    def test_each_exit(self) -> None:
        """A red CI never makes an unreviewed PR ready, nor a reviewed one not.

        So a failed check-ready is never one that CI or pressure later cures: it
        cannot leave ``act`` reading its failure while the PR is ready.
        """
        found = [(said, check_ready(case)[0]) for said, case, _ in EXITS]
        assert_that(found, equal_to([(said, code) for said, _, code in EXITS]))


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
