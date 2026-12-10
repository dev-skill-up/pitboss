"""``act`` refuses a flag its action does not take and one it needs and lacks (#636).

bats-lang/repository-prototype#942 at 2026-12-08T11:34:54Z: after a refused plan
check, ``pitboss act ... --ruling steps --text T`` printed
``Done(do=<Action.PLAN_CHECK: 9>)`` and posted ``Plan check: ok``. No ``--verdict``
was given: ``--ruling steps`` read as the default, so it was not refused as a flag
the plan check does not take, and the verdict read as its default ``ok``, so the
check posted a verdict nobody gave. The state here is quire#1394's (real,
``data/``), whose action is PLAN_CHECK, and then its review (UNREVIEWED -> REVIEW).
"""

import contextlib
import io
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, equal_to

from pitboss import cli, taking
from pitboss.asks import Ask
from pitboss.kinds import Action as Verb
from pitboss.kinds import Grade, Ruling, Verdict

from .cliworld import run
from .doubles import Answering, Table
from .readyworld import Case, plan_check, table_of
from .real import read_answers

# quire#1394 at 0e2bcde: its Plan has no check (keyword: act-flags).
PR = read_answers("bats-lang/quire", 1394)
# The digest of its Plan, as a plan check of it records it.
PLAN_OK = (plan_check("ok", "a21db6907a001fd7"),)

CHECKS = (
    "--overlap-check",
    "none",
    "--quarantine-check",
    "none",
    "--race-check",
    "none",
)


def acted(flags: Sequence[str], comments: Sequence[str] = ()) -> tuple[str, int]:
    """Run ``act`` on quire#1394 with the flags given.

    Args:
        flags: what the caller gives.
        comments: comments added after its own.

    Returns:
        What it printed and how many comments it wrote.
    """
    table = table_of(Case(pr=PR, comments=comments))
    call = Answering(
        inner=Table(answers={**table, "check-runs": PR.answers["check-runs"]})
    )
    with contextlib.redirect_stderr(io.StringIO()):
        _, out = run(cli.main, "act", PR.repo, str(PR.number), *flags, call=call)
    return out, len(call.written)


def refused(why: str, do: Verb = Verb.PLAN_CHECK) -> tuple[str, int]:
    """What ``act`` prints when it refuses, and the writes it makes: none.

    Args:
        why: the reason.
        do: the action refused.

    Returns:
        The line and no writes.
    """
    return f"Refused(do={do!r}, why={why!r})\n", 0


class TestPlanCheckFlags(unittest.TestCase):
    """A plan check takes a verdict and text, and needs the verdict."""

    def test_no_verdict_is_refused(self) -> None:
        """``--ruling steps --text T``, the command of rp#942, posts nothing."""
        found = acted(("--ruling", "steps", "--text", "go"))
        why = "PLAN_CHECK does not take ruling; PLAN_CHECK needs verdict"
        assert_that(found, equal_to(refused(why)))

    def test_text_alone_is_refused(self) -> None:
        """``--text T`` with no verdict posts nothing."""
        found = acted(("--text", "go"))
        assert_that(found, equal_to(refused("PLAN_CHECK needs verdict")))

    def test_each_flag_it_does_not_take_is_refused(self) -> None:
        """``--ruling``, ``--plan`` or ``--execution`` beside a verdict is refused."""
        for flag, value in (
            ("--ruling", "steps"),
            ("--ruling", "escalate"),
            ("--plan", "approved"),
            ("--plan", "changes-needed"),
            ("--execution", "approved"),
        ):
            with self.subTest(flag=flag, value=value):
                found = acted(("--verdict", "ok", flag, value, "--text", "go"))
                name = flag.removeprefix("--")
                why = f"PLAN_CHECK does not take {name}"
                assert_that(found, equal_to(refused(why)))

    def test_a_verdict_is_posted(self) -> None:
        """``--verdict refused --text T`` posts the plan check it says."""
        found = acted(("--verdict", "refused", "--text", "thin"))
        assert_that(found, equal_to((f"Done(do={Verb.PLAN_CHECK!r})\n", 1)))


class TestReviewFlags(unittest.TestCase):
    """A review needs the grade of the Plan as well as of the Execution."""

    def test_no_plan_grade_is_refused(self) -> None:
        """``--execution approved`` alone posts no ``Plan: approved``."""
        flags = ("--execution", "approved", *CHECKS, "--text", "fine")
        found = acted(flags, PLAN_OK)
        assert_that(found, equal_to(refused("REVIEW needs plan", Verb.REVIEW)))

    def test_a_verdict_is_refused(self) -> None:
        """A review takes no ``--verdict``."""
        flags = ("--plan", "approved", "--execution", "approved", *CHECKS)
        found = acted((*flags, "--verdict", "ok", "--text", "fine"), PLAN_OK)
        why = "REVIEW does not take verdict"
        assert_that(found, equal_to(refused(why, Verb.REVIEW)))


class TestRefusal(unittest.TestCase):
    """Each action that writes what the caller says needs it said."""

    def test_what_is_needed(self) -> None:
        """An ask with only text lacks the one thing each action needs."""
        for do, why in (
            (Verb.PLAN_CHECK, "PLAN_CHECK needs verdict"),
            (Verb.RULING, "RULING needs ruling"),
            (
                Verb.REVIEW_PLAN,
                "REVIEW_PLAN needs plan, overlap_check, "
                "quarantine_check, race_check",
            ),
        ):
            with self.subTest(do=do):
                assert_that(taking.refusal(do, Ask(text="x")), equal_to(why))

    def test_what_is_said_is_taken(self) -> None:
        """An ask that says the verdict, the ruling or the grade is not refused."""
        for do, ask in (
            (Verb.PLAN_CHECK, Ask(text="x", verdict=Verdict.OK)),
            (Verb.RULING, Ask(text="x", ruling=Ruling.STEPS)),
            (
                Verb.REVIEW_PLAN,
                Ask(
                    text="x",
                    plan=Grade.APPROVED,
                    overlap_check="none",
                    quarantine_check="none",
                    race_check="none",
                ),
            ),
        ):
            with self.subTest(do=do):
                assert_that(taking.refusal(do, ask), equal_to(""))
