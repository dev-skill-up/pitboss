"""A stale lint holds no plan check, whatever the runner pressure (pitboss#662).

quire#1394 (real, ``data/``) at its head 0e2bcdeac7dca347baf30a3560a88bfff198f988,
as GitHub answered at 2026-12-10T03:21Z: its Plan was refused at 03:13:07Z and
edited at 03:18:19Z, so the current Plan had no check; its commit status
``guidelines-lint`` was ``failure`` (03:13:17Z, before the edit), older than the
check run ``text-lint / lint`` that finished at 03:19:43Z, so the parse reads it as
stale (``Light.OUTDATED``), which a comment runs again. The answers are GitHub's of
2026-12-10 at 03:32Z, with what changed since put back: ``mergeable_state`` was
``clean`` (main moved later, and it read ``behind``), and the run of ``check-ready``
that started at 03:22:12Z was not there yet. ``check-ready`` read PLAN_UNCHECKED ->
PLAN_CHECK, while ``act --verdict ok`` read OUTDATED -> RERUN and, under runner
pressure, was refused and posted nothing. The runs of the repository were not
kept, so ``QUEUE`` is a merge queue run with ten jobs waiting, the pressure ``act``
reported (``Queue(10)``).
"""

import contextlib
import io
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, equal_to

from pitboss import census, cli, hub, parse
from pitboss import facet_types as fc
from pitboss.kinds import Action as Verb

from .cliworld import run
from .doubles import Answering, Table, Writing
from .readyworld import Case, plan_check, table_of
from .real import read_answers
from .workflow_answers import OLDEST, jobs, rows

PR = read_answers("bats-lang/quire", 1394)
PLAN_CHECK = "bats-lang/quire#1394: PLAN_UNCHECKED -> PLAN_CHECK"
COMMENTS = "repos/bats-lang/quire/issues/1394/comments"
REVIEW = "bats-lang/quire#1394: UNREVIEWED -> REVIEW"
# The digest of quire#1394's Plan at that head, as a plan check of it records it.
PLAN_OK = (plan_check("ok", "a21db6907a001fd7"),)
# A review that asks for changes: a head that adds lines to a .md file is not approved.
GRADES = (
    *("--plan", "approved", "--execution", "changes-needed", "--text", "grounds"),
    *("--overlap-check", "none", "--quarantine-check", "none", "--race-check", "none"),
)
QUEUE = {
    "status=queued": rows((11, "merge_group", OLDEST)),
    "status=in_progress": rows(),
    "runs/11/jobs": jobs(*["queued"] * 10),
}


def answered(pressed: bool, comments: Sequence[str] = ()) -> Writing:
    """quire#1394's ``gh`` as recorded, with its check runs and the repository's runs.

    Args:
        pressed: whether the runners are under pressure (``QUEUE``), else idle.
        comments: comments added after its own.

    Returns:
        The runner.
    """
    runs = {True: QUEUE, False: {}}[pressed]
    case = Case(pr=PR, comments=comments)
    recorded = {**table_of(case), "check-runs": PR.answers["check-runs"]}
    return Answering(inner=Table(answers={**runs, **recorded}))


def census_line(sight: fc.Sight, pressed: bool, comments: Sequence[str] = ()) -> str:
    """Read quire#1394 with one sight, and say it as ``census`` does.

    Args:
        sight: what of it is looked at.
        pressed: whether the runners are under pressure.
        comments: comments added after its own.

    Returns:
        Its state and the action the machine takes.
    """
    texts = hub.fetch(answered(pressed, comments), PR.repo, PR.number)
    gates = parse.Gates(sight=sight, pressure=pressed)
    return census.line(PR.repo, parse.pull(texts, PR.repo, PR.number, gates))


def every_line(comments: Sequence[str]) -> Sequence[str]:
    """Read quire#1394 whole and as its CI reads it, the runners idle, then pressed.

    Args:
        comments: comments added after its own.

    Returns:
        The four lines, as ``census`` says them.
    """
    return [
        census_line(sight, pressed, comments)
        for pressed in (False, True)
        for sight in (fc.Sight.WHOLE, fc.Sight.WITHOUT_CI)
    ]


class TestStalePlanCheck(unittest.TestCase):
    """A stale lint is run again after the plan check: both commands read one state."""

    def test_one_state(self) -> None:
        """The whole PR and the PR as its CI reads it are PLAN_UNCHECKED.

        The same with the runners idle and under pressure.
        """
        found = every_line(())
        assert_that(found, equal_to([PLAN_CHECK] * 4))

    def test_check_ready_names_the_plan_check(self) -> None:
        """``pitboss check-ready bats-lang/quire 1394`` names the plan check."""
        with contextlib.redirect_stderr(io.StringIO()):
            printed = run(
                cli.main, "check-ready", PR.repo, str(PR.number), call=answered(False)
            )
        brief = "check the Plan; add no line to a .md or .rst file, only remove lines"
        said = f"{PLAN_CHECK}: PR #1394: {brief} (markup-lines)\n"
        assert_that(printed, equal_to((1, said)))

    def test_act_posts_the_plan_check_under_pressure(self) -> None:
        """``act --verdict ok`` posts the plan check while a merge queue waits."""
        call = answered(True)
        code, out = run(
            cli.main,
            "act",
            PR.repo,
            str(PR.number),
            "--verdict",
            "ok",
            "--text",
            "grounds",
            call=call,
        )
        posted = [(c[3], c[-1].splitlines()[:2]) for c in call.written]
        wanted = ["body=Plan check", "Plan check: ok"]
        done = f"Done(do={Verb.PLAN_CHECK!r})\n"
        assert_that((code, out, posted), equal_to((0, done, [(COMMENTS, wanted)])))


class TestStaleReview(unittest.TestCase):
    """A stale lint is run again after the review too, once the Plan has passed."""

    def test_one_state(self) -> None:
        """The whole PR and the PR as its CI reads it are UNREVIEWED.

        The same with the runners idle and under pressure.
        """
        found = every_line(PLAN_OK)
        assert_that(found, equal_to([REVIEW] * 4))

    def test_act_posts_the_review_under_pressure(self) -> None:
        """``act`` posts the review while a merge queue waits."""
        call = answered(True, PLAN_OK)
        code, out = run(cli.main, "act", PR.repo, str(PR.number), *GRADES, call=call)
        posted = [c[3] for c in call.written]
        done = f"Done(do={Verb.REVIEW!r})\n"
        assert_that((code, out, posted), equal_to((0, done, [COMMENTS])))
