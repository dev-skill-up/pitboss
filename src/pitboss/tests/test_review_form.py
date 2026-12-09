"""``review-form``: the review a reviewer posts, printed by pitboss (pitboss#588).

The PRs are real (quire#1157 as GitHub answered it on 2026-12-01 and pitboss#644 on
2026-12-09, ``real.py``), plan-checked and taken out of draft where a case says so.
What the command prints is posted back as the PR's next comments, and
``check-ready`` reads them.
"""

import contextlib
import dataclasses
import io
import json
import re
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, empty, equal_to

from pitboss import cli, composed, digests, ready

from .cliworld import run
from .readyworld import Case, answers, plan_check, with_statuses
from .real import pull_field, read_answers

QUIRE_PULL = read_answers("bats-lang/quire", 1157)
QUIRE_1157 = ("bats-lang/quire", "1157")
PLAN = digests.plan_digests(str(pull_field(QUIRE_PULL, "body")))[0]
CHECKED = Case(pr=QUIRE_PULL, comments=(plan_check("ok", PLAN),))
OPEN = dataclasses.replace(CHECKED, pull={"draft": False})
CHECKS = (
    "--overlap-check",
    "no published signature changes",
    "--quarantine-check",
    "no test is quarantined",
    "--race-check",
    "no shared state",
    "--text",
    "grounds",
)
APPROVE = ("--execution", "approved", *CHECKS)
GATED = dataclasses.replace(
    OPEN, pr=with_statuses(QUIRE_PULL, ("adversarial-review", "pending"))
)
HEAD = str(json.loads(QUIRE_PULL.answers["pull"])[0]["head"]["sha"])
# pitboss#644: a changes-needed review of its head, then its body edited (pitboss#645).
# Its diff changed a line of SPEC.md, which an approval refuses (pitboss#635), so the
# cases that approve it read its files without that one.
REAL_644 = read_answers("dev-skill-up/pitboss", 644)
FILES_644 = json.loads(REAL_644.answers["files"])[0]
CODE_ONLY = [[f for f in FILES_644 if not f["filename"].endswith(".md")]]
BODY_FIXED = Case(
    pr=dataclasses.replace(
        REAL_644, answers={**REAL_644.answers, "files": json.dumps(CODE_ONLY)}
    )
)
PITBOSS_644 = ("dev-skill-up/pitboss", "644")


def ready_of(case: Case, pr: tuple[str, str] = QUIRE_1157) -> tuple[int, str]:
    """Run ``check-ready`` on a case, as the repository's job does.

    Args:
        case: the PR and its changes.
        pr: the PR's repository and number.

    Returns:
        The exit status and the state it printed.
    """
    code, out = run(cli.main, "check-ready", *pr, call=answers(case))
    return code, out.split()[1]


def printed(
    case: Case, *flags: str, pr: tuple[str, str] = QUIRE_1157
) -> tuple[int, Sequence[str]]:
    """Run ``review-form`` on a case.

    Args:
        case: the PR and its changes.
        *flags: the grades, checks and grounds.
        pr: the PR's repository and number.

    Returns:
        The exit status and each comment printed.
    """
    code, out = run(cli.main, "review-form", *pr, *flags, call=answers(case))
    return code, [c.strip("\n") for c in out.split(ready.END) if c.strip()]


def posted(case: Case, comments: Sequence[str]) -> Case:
    """Add the printed comments after a case's own.

    Args:
        case: the PR and its changes.
        comments: what ``review-form`` printed.

    Returns:
        The case with them posted.
    """
    return dataclasses.replace(case, comments=(*case.comments, *comments))


class TestReviewForm(unittest.TestCase):
    """What ``review-form`` prints, read back by ``check-ready``."""

    def test_approval_is_read_as_a_review(self) -> None:
        """A plan check and the printed approval of the head: check-ready is green."""
        code, comments = printed(OPEN, *APPROVE)
        assert_that((code, len(comments)), equal_to((0, 1)))
        assert_that(comments[0], equal_to(comments[0].strip()))
        assert_that(ready_of(posted(OPEN, comments)), equal_to((0, "QUEUEABLE")))

    def test_form_lines(self) -> None:
        """The comment has the lines the parser reads, with the PR's digests."""
        _, [comment] = printed(OPEN, *APPROVE)
        words = [line.split(":")[0] for line in comment.splitlines()[1:6]]
        assert_that(
            words, equal_to(["Plan", "Execution", "Verdict", "Body", "Plan-digest"])
        )

    def test_changes_needed_is_read_as_a_rejection(self) -> None:
        """The printed review asking for changes: check-ready is red, rejected."""
        _, comments = printed(OPEN, "--execution", "changes-needed", *CHECKS)
        assert_that(ready_of(posted(OPEN, comments)), equal_to((1, "REJECTED")))

    def test_draft_gets_a_plan_review(self) -> None:
        """A draft's Plan review grades no Execution; the draft is approved."""
        code, comments = printed(CHECKED, *CHECKS)
        assert_that(code, equal_to(0))
        assert_that(
            ready_of(posted(CHECKED, comments)), equal_to((1, "DRAFT_APPROVED"))
        )

    def test_no_review_due(self) -> None:
        """No plan check yet: the machine names no review, so nothing is printed."""
        unchecked = dataclasses.replace(OPEN, comments=())
        assert_that(printed(unchecked, *APPROVE), equal_to((1, [])))

    def test_missing_checks(self) -> None:
        """A review without its grades and checks is refused, and nothing printed."""
        code, comments = printed(OPEN)
        assert_that(code, equal_to(1))
        assert_that(comments, empty())


class TestBodyFixed(unittest.TestCase):
    """A changes-needed review, then a fix made in the body alone (pitboss#645)."""

    def test_body_edited_is_reviewed_again(self) -> None:
        """pitboss#644: its body is not the one its review read: REVIEW is due.

        The state is ``UNREVIEWED``, which the machine maps to ``REVIEW``.
        """
        _, out = run(cli.main, "check-ready", *PITBOSS_644, call=answers(BODY_FIXED))
        assert_that(out.split(": ")[1], equal_to("UNREVIEWED -> REVIEW"))

    def test_body_edited_gets_the_form(self) -> None:
        """pitboss#644: ``review-form`` writes the review of the same head."""
        code, comments = printed(BODY_FIXED, *APPROVE, pr=PITBOSS_644)
        assert_that((code, len(comments)), equal_to((0, 1)))

    def test_the_real_head_is_not_approved(self) -> None:
        """pitboss#644 as it was: its SPEC.md line refuses the approval (#635)."""
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            code, comments = printed(Case(pr=REAL_644), *APPROVE, pr=PITBOSS_644)
        named = "`SPEC.md` gets 1 added line;" in said.getvalue()
        assert_that((code, comments, named), equal_to((1, [], True)))

    def test_fresh_approval_ends_the_rejection(self) -> None:
        """pitboss#644: the fresh approval of the head is the review that decides.

        Its check runs are quire's names, not the ones pitboss's base requires, so
        past the review they read as missing (pitboss#595).
        """
        _, comments = printed(BODY_FIXED, *APPROVE, pr=PITBOSS_644)
        assert_that(
            ready_of(posted(BODY_FIXED, comments), PITBOSS_644),
            equal_to((0, "RECHECK_MISSING")),
        )

    def test_an_approval_on_record_is_no_approval(self) -> None:
        """pitboss#644's approval posted onto its real files (SPEC.md +1) does not
        pass check-ready: the head is reviewed again (#635)."""
        _, comments = printed(BODY_FIXED, *APPROVE, pr=PITBOSS_644)
        assert_that(
            ready_of(posted(Case(pr=REAL_644), comments), PITBOSS_644),
            equal_to((1, "UNREVIEWED")),
        )

    def test_body_unchanged_is_still_rejected(self) -> None:
        """A body as the review read it: still rejected, and no review is due."""
        _, comments = printed(OPEN, "--execution", "changes-needed", *CHECKS)
        rejected = posted(OPEN, comments)
        assert_that(
            (ready_of(rejected), printed(rejected, *APPROVE)),
            equal_to(((1, "REJECTED"), (1, []))),
        )

    def test_second_rejection_stays_for_the_ruling(self) -> None:
        """Two rejections, then the body edited: still REJECTED_AGAIN, for a ruling."""
        _, comments = printed(OPEN, "--execution", "changes-needed", *CHECKS)
        body = "Fixed.\n\n" + str(pull_field(QUIRE_PULL, "body"))
        edited = dataclasses.replace(
            posted(OPEN, [*comments, *comments]), pull={"draft": False, "body": body}
        )
        assert_that(ready_of(edited), equal_to((1, "REJECTED_AGAIN")))

    def test_body_edited_after_approval_stays_approved(self) -> None:
        """An approval, then the body edited: still approved, no review is due.

        The review grades ``APPROVED``; with green checks under the merge queue
        the state is ``QUEUEABLE``, as for any approved head.
        """
        _, comments = printed(OPEN, *APPROVE)
        body = "Fixed.\n\n" + str(pull_field(QUIRE_PULL, "body"))
        edited = with_body(posted(OPEN, comments), body)
        assert_that(ready_of(edited), equal_to((0, "QUEUEABLE")))

    def test_plan_edited_stales_the_plan_check(self) -> None:
        """A Plan edited after the rejection: its plan check is due first, as before."""
        _, comments = printed(OPEN, "--execution", "changes-needed", *CHECKS)
        body = str(pull_field(QUIRE_PULL, "body")).replace("## Plan\n", "## Plan\nx\n")
        edited = with_body(posted(OPEN, comments), body)
        assert_that(ready_of(edited), equal_to((1, "PLAN_UNCHECKED")))


class TestGateForm(unittest.TestCase):
    """A repository with a gate reads a second form (keyword: gate)."""

    def test_queue_then_gate(self) -> None:
        """A plan-checked open PR: the queue's form, then the gate's."""
        code, comments = printed(GATED, *APPROVE)
        assert_that((code, len(comments)), equal_to((0, 2)))
        assert_that(comments[0].splitlines()[1].split(":")[0], equal_to("Plan"))
        assert_that(comments[1], equal_to(printed(ungated(), *APPROVE)[1][0]))

    def test_gate_lines(self) -> None:
        """The gate's comment reviews the head once and gives one verdict."""
        _, [_, gate] = printed(GATED, *APPROVE)
        reviewed = lines_of(r"Reviewed: ([0-9a-f]{40})", gate)
        assert_that(
            (reviewed, len(lines_of("Verdict: .*", gate))), equal_to(([HEAD], 1))
        )

    def test_both_posted_is_ready(self) -> None:
        """Both forms posted: check-ready is green."""
        _, comments = printed(GATED, *APPROVE)
        assert_that(ready_of(posted(GATED, comments)), equal_to((0, "CHECKS_PENDING")))

    def test_queue_form_alone_is_ungated(self) -> None:
        """Only the queue's form posted: the gate has no review of the head."""
        _, comments = printed(GATED, *APPROVE)
        assert_that(ready_of(posted(GATED, comments[:1])), equal_to((1, "UNGATED")))

    def test_ungated_prints_the_gate_form_alone(self) -> None:
        """An UNGATED PR: only the gate's form is printed."""
        code, comments = printed(ungated(), *APPROVE)
        assert_that((code, len(comments)), equal_to((0, 1)))
        assert_that(comments[0].splitlines()[0], equal_to(composed.GATE_FIRST))


def lines_of(pattern: str, comment: str) -> Sequence[str]:
    """Find the whole lines of a comment that match a pattern.

    Args:
        pattern: the line, with at most one group.
        comment: the comment.

    Returns:
        What each matching line's group holds, or the line.
    """
    return re.findall(f"^{pattern}$", comment, re.MULTILINE)


def with_body(case: Case, body: str) -> Case:
    """Take a case out of draft with its body edited.

    Args:
        case: the PR and its changes.
        body: the new body.

    Returns:
        The case.
    """
    return dataclasses.replace(case, pull={"draft": False, "body": body})


def ungated() -> Case:
    """The gated PR with only the queue's approval of its head posted.

    Returns:
        The case.
    """
    _, comments = printed(GATED, *APPROVE)
    return posted(GATED, comments[:1])
