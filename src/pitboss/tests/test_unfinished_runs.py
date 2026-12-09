"""A run that ended with no verdict on the PR is run again, once (pitboss#595).

A newest run that was cancelled (quire#1349's ``recheck``, pitboss#613), or whose
runner was lost (quire#1357's ``e2e (reading-tools)``, pitboss#633), says nothing
of the PR: its job is run again, not fixed by a push. Its first attempt only: a
second attempt that ends the same way is a failure, PUSH. A newest run that
passed is not run again (quire#1306's check-ready, pitboss#607). The answers are
GitHub's for those jobs (``data/bats-lang/quire/jobs``), read on 2026-12-09.
"""

import dataclasses
import json
import unittest
from collections.abc import Sequence

from pitboss import cli, hub, kinds, parse
from pitboss.handles import Note

from . import world
from .cliworld import fake, run
from .doubles import Answering, Table
from .patterns import has, same
from .real import DATA

JOBS = DATA / "bats-lang" / "quire" / "jobs"
CANCELLED = 145957480544  # quire#1349's recheck, cancelled, attempt 1
LOST = 146327730467  # quire#1357's e2e (reading-tools), runner lost, attempt 1
AGAIN = 146360848641  # its attempt 2, which died the same way


def saved(name: str) -> str:
    """Read one answer GitHub gave for a job.

    Args:
        name: the file, without ``.json``.

    Returns:
        Its text.
    """
    return (JOBS / f"{name}.json").read_text()


def head_of(job: int) -> str:
    """The check runs of PR 3's head: a green check, and the job's check run.

    Args:
        job: the job.

    Returns:
        The slurped answer.
    """
    row = json.loads(saved(f"{job}-check-run"))[0]
    green = json.loads(world.checks(*world.GREEN))[0]["check_runs"]
    return json.dumps([{"check_runs": [*green, row]}])


def next_line(job: int, notes: int, attempt: int) -> str:
    """Run ``next`` on PR 3, approved, whose newest run of a check is a real job's.

    The job's own answers are looked up first: the path of its annotations holds
    ``check-runs``, which the faked ``gh`` answers with the check runs.

    Args:
        job: the job whose check run is at the head.
        notes: the job whose annotations its check run has.
        attempt: the job whose answer (its attempt) the job's read gives.

    Returns:
        What ``next`` printed.
    """
    own = {
        f"check-runs/{job}/annotations": saved(f"{notes}-annotations"),
        f"actions/jobs/{job}": saved(str(attempt)),
    }
    rest = fake(runs={"check-runs": head_of(job)})

    def call(args: Sequence[str]) -> str:
        """Answer a job's own path, else as the faked ``gh`` does.

        Args:
            args: the arguments of the program.

        Returns:
            The answer.
        """
        return next((v for k, v in own.items() if k in args[-1]), "") or rest(args)

    return on_pr_3("next", call)[1]


def on_pr_3(verb: str, call: hub.Runner) -> tuple[int, str]:
    """Run a command of pitboss on PR 3 of ``o/r``.

    Args:
        verb: the command.
        call: its ``gh``.

    Returns:
        The exit status and what it printed.
    """
    return run(cli.main, verb, "o/r", "3", call=call)


class TestCancelled(unittest.TestCase):
    """quire#1349: check run 145957480544 of ``recheck`` was cancelled."""

    def test_next_runs_its_job_again(self) -> None:
        """``next`` prints the recheck of that job, not PUSH."""
        out = next_line(CANCELLED, CANCELLED, CANCELLED)
        has(out, f"RERUN_JOB: PR #3: recheck recheck: run its job {CANCELLED} again")
        same("PUSH" in out, False)


class TestAttemptUnread(unittest.TestCase):
    """A run with no verdict whose job was not read cannot be read."""

    def test_it_is_unparseable(self) -> None:
        """Its attempt is unknown: the job's answer is named, not guessed."""
        note = Note(check="recheck", text=saved(f"{CANCELLED}-annotations"))
        texts = world.pull_texts(checks=head_of(CANCELLED))
        found = parse.pull(dataclasses.replace(texts, notes=[note]), "o/r", 3)
        same(world.why(found), (kinds.Source.RUNS, "json"))


class TestRunnerLost(unittest.TestCase):
    """quire#1357: the runner of job 146327730467 lost communication."""

    def test_the_first_attempt_is_run_again(self) -> None:
        """Its first attempt is run again, not fixed by a push."""
        out = next_line(LOST, LOST, LOST)
        has(out, f"RERUN_JOB: PR #3: recheck e2e (reading-tools): run its job {LOST}")
        same("PUSH" in out, False)

    def test_a_second_attempt_lost_the_same_way_is_a_failure(self) -> None:
        """Attempt 2 of the job, its runner lost too: PUSH."""
        has(next_line(LOST, LOST, AGAIN), "PUSH: PR #3: fix the failed checks")

    def test_the_real_second_attempt_is_a_failure(self) -> None:
        """Job 146360848641, attempt 2, as GitHub answered it: PUSH."""
        has(next_line(AGAIN, AGAIN, AGAIN), "PUSH: PR #3: fix the failed checks")


class TestPassed(unittest.TestCase):
    """quire#1306: attempt 2 of check-ready (run 47414027679) passed."""

    def test_recheck_ready_runs_nothing_again(self) -> None:
        """Attempts 1 (failure) and 2 (success) at the head: no RERUN_JOB."""
        suite = {"check_suite": {"id": 128219271050}}
        rows = [
            {"id": 145324881352, "conclusion": "failure"},
            {"id": 145336054818, "conclusion": "success"},
        ]
        runs = [
            {**r, **suite, "name": "check-ready", "status": "completed"} for r in rows
        ]
        table = {
            "check-runs": json.dumps([{"check_runs": runs}]),
            "pulls/3": world.pull(),
        }
        call = Answering(inner=Table(answers=table))
        code, out = on_pr_3("recheck-ready", call)
        same((code, call.written), (0, []))
        has(out, "RECHECK_PASSED -> WAIT")
        same("RERUN_JOB" in out, False)
