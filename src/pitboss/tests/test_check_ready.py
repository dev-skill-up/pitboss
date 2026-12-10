"""``check-ready``: a PR's state with its CI not looked at, past the plan check or not.

The PRs are real (quire#1157, quire#1147, xml-tree#77 and pitboss#584, as GitHub
answered them on 2026-12-01, ``real.py``); each case changes one thing of one of
them, the way GitHub would answer it, and runs the command against those answers.
"""

import contextlib
import dataclasses
import io
import json
import unittest
from collections.abc import Callable, Mapping

from hamcrest import assert_that, equal_to

from pitboss import cli, digests, hub, machine, parse
from pitboss import facet_types as fc
from pitboss.kinds import Tag

from . import world
from .cliworld import fake, run
from .readyworld import (
    OWN_RED_RUNS,
    RED_RUNS,
    RUNNING_RUNS,
    Case,
    Runs,
    answers,
    plan_check,
)
from .real import PullAnswers, pull_field, read_answers, unmarked

UNCHECKED_PULL = read_answers("bats-lang/quire", 1157)
REVIEWED_PULL = unmarked(read_answers("bats-lang/quire", 1147))
RELOCK_PULL = read_answers("bats-lang/xml-tree", 77)
# pitboss#584 at its head, as pitboss's own check-ready job (pitboss#587) reads it.
PITBOSS_PULL = read_answers("dev-skill-up/pitboss", 584)
HEAD: str = json.loads(PITBOSS_PULL.answers["pull"])[0]["head"]["sha"]
PLAN = digests.plan_digests(str(pull_field(PITBOSS_PULL, "body")))[0]
PLAN_OK = plan_check("ok", PLAN)
APPROVED = world.review(head=HEAD, digest=PLAN)
# The states of what is not a PR: tickets, branches, runners and reruns.
NOT_PULLS = {Tag[name] for name in """UNPRIORITIZED TICKET_NEEDS_PR TICKET_HAS_PR
    TICKET_REOPENED
    TICKET_BLOCKED TICKET_CONDITIONAL TICKET_SPLIT TICKET_PIECE TICKET_PRESSED OVERDUE
    BRANCH_STALE TICKET_LOW_PRIORITY
    PRESSURE_QUEUE PRESSURE_BACKLOG RECHECK_FINISHED
    RECHECK_RUNNING RECHECK_PASSED RECHECK_SKIPPED RUN_WAITING
    RUN_NEVER_STARTED""".split()}
QUEUE_BRANCH = "gh-readonly-queue/main/pr-{}-" + "c" * 40
# The checks pitboss#584's base requires (its ``rules``), green, beside check-ready's
# own run.
REQUIRED: Runs = (
    ("check-ready", "in_progress", None),
    *[
        (f"{name} on Python {version} (ubuntu-latest)", "completed", "success")
        for name, version in (
            ("branches", "3.14"),
            ("build", "3.14"),
            ("docs", "3.14"),
            ("dry_release", "3.13"),
            ("lint", "3.14"),
            ("mypy", "3.14"),
            ("tests-3.12", "3.12"),
            ("tests-3.13", "3.13"),
            ("tests-3.14", "3.14"),
        )
    ],
)


def plan_of_1157() -> str:
    """The digest of quire#1157's Plan as it is.

    Returns:
        The digest.
    """
    return digests.plan_digests(str(pull_field(UNCHECKED_PULL, "body")))[0]


def ready(case: Case, pr: str = "") -> tuple[int, str]:
    """Run ``check-ready`` on a case.

    Args:
        case: the PR and its changes.
        pr: what the command is given for the PR, its number by default.

    Returns:
        The exit status and the state it printed.
    """
    argv = ("check-ready", case.pr.repo, pr or str(case.pr.number))
    with contextlib.redirect_stderr(io.StringIO()):
        code, out = run(cli.main, *argv, call=answers(case))
    return code, out.split(": ")[1].split(" ->")[0]


# quire#1157 is a draft; its one comment is a review in no form pitboss reads.
UNCHECKED = Case(pr=UNCHECKED_PULL)


def checked(word: str, digest: str) -> Case:
    """quire#1157 with a plan check after its own comments.

    Args:
        word: ``ok`` or ``refused``.
        digest: the digest of the Plan it checked.

    Returns:
        The case.
    """
    return dataclasses.replace(UNCHECKED, comments=(plan_check(word, digest),))


CHECKED = checked("ok", plan_of_1157())
# quire#1147 is plan-checked, reviewed and approved at its head.
REVIEWED = Case(pr=REVIEWED_PULL)


def rejected(times: int) -> Case:
    """quire#1147 with reviews of its head that ask for changes after its own.

    Args:
        times: how many.

    Returns:
        The case.
    """
    head: dict[str, str] = json.loads(REVIEWED_PULL.answers["pull"])[0]["head"]
    plan = digests.plan_digests(str(pull_field(REVIEWED_PULL, "body")))[0]
    review = world.review(execution="changes needed", head=head["sha"], digest=plan)
    return dataclasses.replace(REVIEWED, comments=(review,) * times)


def merged(case: Case, **pull: object) -> Case:
    """Replace fields of a case's PR.

    Args:
        case: the PR.
        **pull: the fields.

    Returns:
        The PR with them.
    """
    return dataclasses.replace(case, pull={**case.pull, **pull})


def edited(pr: PullAnswers) -> str:
    """A real PR's body with a step added to its Plan.

    Args:
        pr: the PR.

    Returns:
        The body.
    """
    body = str(pull_field(pr, "body"))
    return body.replace("## Plan\n", "## Plan\n\nOne more step.\n", 1)


CONDITIONS: Mapping[str, Callable[[Case], Case]] = {
    "conflicting": lambda c: merged(c, mergeable_state="dirty"),
    "behind": lambda c: dataclasses.replace(
        merged(c, mergeable_state="behind"), queue=False
    ),
    "red": lambda c: dataclasses.replace(c, checks=RED_RUNS),
    "running": lambda c: dataclasses.replace(c, checks=RUNNING_RUNS),
    "none run": lambda c: dataclasses.replace(c, checks=()),
    "check-ready red": lambda c: dataclasses.replace(c, checks=OWN_RED_RUNS),
}


def whole(case: Case) -> Tag:
    """Read a case as ``act`` and ``next`` do: everything looked at.

    Args:
        case: the PR and its changes.

    Returns:
        The tag of its state.
    """
    texts = hub.fetch(answers(case), case.pr.repo, case.pr.number)
    return parse.pull(texts=texts, repo=case.pr.repo, wanted=case.pr.number).tag


class TestCheckReadyStates(unittest.TestCase):
    """The exit status and the state of ``check-ready`` for each state of a PR."""

    def test_no_plan_check(self) -> None:
        """quire#1157 as it is: no plan check of its Plan, so not ready."""
        assert_that(ready(UNCHECKED), equal_to((1, "PLAN_UNCHECKED")))

    def test_plan_refused(self) -> None:
        """A refusal of the current Plan is not ready."""
        case = checked("refused", plan_of_1157())
        assert_that(ready(case), equal_to((1, "PLAN_REFUSED")))

    def test_plan_ok_of_another_plan(self) -> None:
        """A passing check of another digest than the Plan's is not ready."""
        case = checked("ok", "0000000000000000")
        assert_that(ready(case), equal_to((1, "PLAN_UNCHECKED")))

    def test_plan_ok_by_an_untrusted_author(self) -> None:
        """A passing check by an author who is not trusted is not ready."""
        # Its author reads ``read``, as GitHub answers for ghost (keyword: trust).
        reader = {
            "someone": read_answers("dev-skill-up/pitboss", 589).permissions["ghost"]
        }
        case = dataclasses.replace(
            CHECKED, association="CONTRIBUTOR", permissions=reader
        )
        assert_that(ready(case), equal_to((1, "PLAN_UNCHECKED")))

    def test_plan_edited_after_the_check(self) -> None:
        """quire#1157 with its Plan edited after a passing check is not ready."""
        case = merged(CHECKED, body=edited(UNCHECKED_PULL))
        assert_that(ready(case), equal_to((1, "PLAN_UNCHECKED")))

    def test_plan_edited_after_a_real_check(self) -> None:
        """quire#1147 with its Plan edited after its real plan check: not ready."""
        case = Case(pr=REVIEWED_PULL, pull={"body": edited(REVIEWED_PULL)})
        assert_that(ready(case), equal_to((1, "PLAN_UNCHECKED")))

    def test_plan_ok(self) -> None:
        """quire#1157 (a draft) with a passing plan check and no review: not ready."""
        assert_that(ready(CHECKED), equal_to((1, "DRAFT_UNREVIEWED")))

    def test_real_plan_check_and_review(self) -> None:
        """quire#1147 without its .md files: a real plan check and review: ready."""
        assert_that(ready(REVIEWED), equal_to((0, "QUEUEABLE")))

    def test_rejected(self) -> None:
        """quire#1147 with a review of its head that asks for changes: not ready."""
        assert_that(ready(rejected(1)), equal_to((1, "REJECTED")))

    def test_rejected_again(self) -> None:
        """quire#1147 with two reviews that ask for changes: not ready."""
        assert_that(ready(rejected(2)), equal_to((1, "REJECTED_AGAIN")))

    def test_relock(self) -> None:
        """xml-tree#77, the daily relock's PR, has no Plan to check: ready.

        Its one required check green, it reads as the relock it is.
        """
        case = Case(pr=RELOCK_PULL, checks=(("check / check", "completed", "success"),))
        assert_that(ready(case), equal_to((0, "RELOCK")))

    def test_out_of_draft_unchecked(self) -> None:
        """quire#1157 out of draft with no plan check is not ready, as the draft."""
        case = merged(UNCHECKED, draft=False)
        assert_that(ready(case), equal_to((1, "PLAN_UNCHECKED")))

    def test_out_of_draft_checked(self) -> None:
        """quire#1157 out of draft, plan-checked and not reviewed: not ready."""
        case = merged(CHECKED, draft=False)
        assert_that(ready(case), equal_to((1, "UNREVIEWED")))


class TestCheckReadyConditions(unittest.TestCase):
    """What CI, a base ahead of the PR and the merge queue give leaves the answer."""

    def test_ci_and_base_do_not_change_an_unchecked_pr(self) -> None:
        """Behind, red, running, none run: no plan check is not ready.

        A conflict is read as the sweep reads it, CONFLICT, not ready either
        (pitboss#662).
        """
        found = {c: ready(CONDITIONS[c](UNCHECKED)) for c in CONDITIONS}
        expected = {c: (1, "PLAN_UNCHECKED") for c in CONDITIONS}
        assert_that(found, equal_to({**expected, "conflicting": (1, "CONFLICT")}))

    def test_ci_and_base_do_not_change_a_ready_pr(self) -> None:
        """Behind, red, running, none run: a reviewed PR is ready.

        The state named past the review is the one its checks are in, a failure
        not read (pitboss#595): ``android / smoke-test``, which the base requires,
        has no run in ``red`` and ``none run``. A conflict cannot merge: CONFLICT,
        as the sweep reads it (pitboss#662).
        """
        found = {c: ready(CONDITIONS[c](REVIEWED)) for c in CONDITIONS}
        expected = {
            "conflicting": (1, "CONFLICT"),
            "behind": (0, "MERGEABLE"),
            "red": (0, "RECHECK_MISSING"),
            "running": (0, "CHECKS_PENDING"),
            "none run": (0, "RECHECK_MISSING"),
            "check-ready red": (0, "QUEUEABLE"),
        }
        assert_that(found, equal_to(expected))

    def test_merge_queue_branch(self) -> None:
        """Run for a merge queue's branch, the command reads the PR it names."""
        found = (
            ready(UNCHECKED, QUEUE_BRANCH.format(1157)),
            ready(REVIEWED, QUEUE_BRANCH.format(1147)),
        )
        assert_that(found, equal_to(((1, "PLAN_UNCHECKED"), (0, "QUEUEABLE"))))

    def test_queue_branch_with_its_ref(self) -> None:
        """The branch may be given as its full ref."""
        branch = "refs/heads/" + QUEUE_BRANCH.format(1147)
        assert_that(ready(REVIEWED, branch)[0], equal_to(0))

    def test_not_a_pr(self) -> None:
        """What is neither a number nor a queue branch is refused, not ready."""
        with self.assertRaises(SystemExit):
            run(cli.main, "check-ready", "o/r", "main")


class TestReadWhole(unittest.TestCase):
    """What ``act`` and ``next`` read of the same PRs, everything looked at."""

    def test_the_conditions_are_states_of_their_own(self) -> None:
        """Read whole, conflict, behind and red are states before the plan check."""
        names = ("conflicting", "behind", "red")
        found = {c: whole(CONDITIONS[c](CHECKED)) for c in names}
        expected = {
            "conflicting": Tag.CONFLICT,
            "behind": Tag.BEHIND,
            "red": Tag.CHECK_RED,
        }
        assert_that(found, equal_to(expected))

    def test_check_ready_red_is_not_a_failure(self) -> None:
        """Read whole, a red check-ready leaves the plan check to say why."""
        own = CONDITIONS["check-ready red"]
        found = [whole(own(c)) for c in (UNCHECKED, CHECKED)]
        assert_that(found, equal_to([Tag.PLAN_UNCHECKED, Tag.DRAFT_UNREVIEWED]))

    def test_without_ci_is_a_flag(self) -> None:
        """The same parser, with the flag, does not read the checks."""
        texts = world.pull_texts(run=(("ci", "completed", "failure"),))
        gates = parse.Gates(sight=fc.Sight.WITHOUT_CI)
        found = (
            parse.pull(texts, "o/r", 3).tag,
            parse.pull(texts, "o/r", 3, gates).tag,
        )
        assert_that(found, equal_to((Tag.CHECK_RED, Tag.CHECKS_PENDING)))

    def test_a_stale_check_ready_job_is_not_read(self) -> None:
        """A check-ready job that started before an input changed is not outdated.

        It failed before the PR was ready, so its job runs again (pitboss#599).
        """
        found = tuple(
            parse.pull(stale_job(name), "o/r", 3).tag
            for name in ("check-ready", "canonical-files")
        )
        assert_that(found, equal_to((Tag.RECHECK_READY, Tag.OUTDATED)))


def stale_job(name: str) -> parse.Texts:
    """A PR whose one failed job started before an input it read changed.

    Args:
        name: the job.

    Returns:
        The texts.
    """
    seen = world.seen(name, world.commits(world.AFTER))
    failed = world.failed().replace("canonical-files", name)
    return world.pull_texts(checks=failed, learned=[seen])


class TestCheckReadyRule(unittest.TestCase):
    """The rule and the command's failures."""

    def test_every_state_of_a_pr_has_a_row(self) -> None:
        """The rule names every state the parser gives a PR, and only those."""
        assert_that(set(machine.MERGE_READY), equal_to(set(Tag) - NOT_PULLS))

    def test_unparseable(self) -> None:
        """A PR that cannot be read is not ready."""
        code, _ = run(cli.main, "check-ready", "o/r", "3", call=fake(broken=True))
        assert_that(code, equal_to(1))


class TestPitbossCheckReady(unittest.TestCase):
    """The answer of pitboss's job for each step of a pitboss PR."""

    def test_no_plan_check(self) -> None:
        """pitboss#584 as it is has no plan check: the job is red."""
        assert_that(ready(Case(pr=PITBOSS_PULL)), equal_to((1, "PLAN_UNCHECKED")))

    def test_plan_check_no_review(self) -> None:
        """A passing plan check and no review: the job is red."""
        case = Case(pr=PITBOSS_PULL, comments=(PLAN_OK,))
        assert_that(ready(case), equal_to((1, "UNREVIEWED")))

    def test_plan_check_and_approval(self) -> None:
        """A passing plan check and an approving review of the head: green."""
        case = Case(pr=PITBOSS_PULL, comments=(PLAN_OK, APPROVED), checks=REQUIRED)
        assert_that(ready(case), equal_to((0, "MERGEABLE")))

    def test_its_own_run_red(self) -> None:
        """The job's own earlier red run does not keep a ready PR red."""
        own = (("check-ready", "completed", "failure"), *REQUIRED)
        case = Case(pr=PITBOSS_PULL, comments=(PLAN_OK, APPROVED), checks=own)
        assert_that(ready(case), equal_to((0, "MERGEABLE")))
