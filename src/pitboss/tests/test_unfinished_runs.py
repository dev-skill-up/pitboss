"""A run that ended with no verdict on the PR is run again, once (pitboss#595).

A newest run that was cancelled (quire#1349's ``recheck``, pitboss#613), or whose
runner was lost (quire#1357's ``e2e (reading-tools)``, pitboss#633), says nothing
of the PR: its job is run again, not fixed by a push. Its first attempt only: a
second attempt that ends the same way is a failure, PUSH. A newest run that
passed is not run again (quire#1306's check-ready, pitboss#607). The answers are
GitHub's for those jobs (``data/bats-lang/quire/jobs``), read on 2026-12-09; a log
is the tail of the job's log, its runner's shutdown line in it.
"""

import dataclasses
import json
import unittest
from collections.abc import Mapping, Sequence
from typing import Protocol

from pitboss import cli, hub, kinds, outcomes, parse, runner
from pitboss.handles import Note

from . import noted, world
from .cliworld import fake, run, run_next
from .doubles import Answering, Table
from .patterns import has, same
from .real import DATA

JOBS = DATA / "bats-lang" / "quire" / "jobs"
CANCELLED = 145957480544  # quire#1349's recheck, cancelled, attempt 1
LOST = 146327730467  # quire#1357's e2e (reading-tools), runner lost, attempt 1
AGAIN = 146360848641  # its attempt 2, which died the same way
FIX_E2E = "PR #3: fix the failed checks e2e (reading-tools)"


def saved(name: str, kind: str = "json") -> str:
    """Read one answer GitHub gave for a job.

    Args:
        name: the file, without its kind.
        kind: ``json``, or ``txt`` for the tail of a log.

    Returns:
        Its text.
    """
    return (JOBS / f"{name}.{kind}").read_text()


def logged(job: int) -> str:
    """Read the tail of a job's log, as GitHub gave it.

    Args:
        job: the job.

    Returns:
        Its text.
    """
    return saved(f"{job}-log", "txt")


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


class Asked(Protocol):
    """A ``gh`` that remembers the paths it was asked for."""

    @property
    def paths(self) -> Sequence[str]:
        """The paths it was asked for, in order.

        Returns:
            The paths.
        """

    def __call__(self, args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of the program.

        Returns:
            The answer.
        """


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Own:
    """A ``gh`` that answers a job's own paths first, else as another does.

    The path of a job's annotations holds ``check-runs``, which the faked ``gh``
    answers with the check runs, and the path of its log holds the job's. An
    answer that starts with ``gh: `` is what ``gh`` says when the read fails, so
    the call fails with it.

    Attributes:
        answers: the answer for each path it contains, in order.
        rest: answers every other call.
    """

    answers: Mapping[str, str]
    rest: hub.Runner
    _asked: list[str] = dataclasses.field(default_factory=list)

    @property
    def paths(self) -> Sequence[str]:
        """The paths it was asked for, in order.

        Returns:
            The paths.
        """
        return self._asked

    def __call__(self, args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of the program.

        Returns:
            The answer.

        Raises:
            outcomes.Failure: the answer is what ``gh`` says when it fails.
        """
        self._asked.append(args[-1])
        found = [v for k, v in self.answers.items() if k in args[-1]]
        if found and found[0].startswith("gh: "):
            raise outcomes.Failure.of(status=1, message=found[0])
        return found[0] if found else self.rest(args)


def own_of(job: int, notes: int, answer: str, log: str) -> Asked:
    """The ``gh`` of PR 3, approved, whose newest run of a check is a real job's.

    Args:
        job: the job whose check run is at the head.
        notes: the job whose annotations its check run has.
        answer: what the job's read gives (its attempt).
        log: the job's log, as GitHub gives it.

    Returns:
        The runner.
    """
    own = {
        f"check-runs/{job}/annotations": saved(f"{notes}-annotations"),
        f"actions/jobs/{job}/logs": log,
        f"actions/jobs/{job}": answer,
        **noted.READABLE,
    }
    return Own(answers=own, rest=fake(runs={"check-runs": head_of(job)}))


def next_line(job: int, notes: int, attempt: int, log: str = "") -> str:
    """Run ``next`` on PR 3 (``own_of``), the job's answer a real job's.

    Args:
        job: the job whose check run is at the head.
        notes: the job whose annotations its check run has.
        attempt: the job whose answer (its attempt) the job's read gives.
        log: the job's log, as GitHub gives it.

    Returns:
        What ``next`` printed.
    """
    return run_next(cli.main, own_of(job, notes, saved(str(attempt)), log))[1]


def unread(note: Note, job: int) -> tuple[kinds.Source, str]:
    """Parse PR 3, whose newest run of a check is a real job's, with one note.

    Args:
        note: what the edge read of the job's check run.
        job: the job.

    Returns:
        What the Unparseable names.
    """
    texts = world.pull_texts(checks=head_of(job))
    failed = dataclasses.replace(texts.failed, notes=[note])
    return world.why(parse.pull(dataclasses.replace(texts, failed=failed), "o/r", 3))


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
        note = Note(check="recheck", text=saved(f"{CANCELLED}-annotations"), repo="o/r")
        same(unread(note, CANCELLED), (kinds.Source.RUNS, "json"))


class TestRunnerLost(unittest.TestCase):
    """quire#1357: the runner of job 146327730467 lost communication."""

    def test_the_first_attempt_is_run_again(self) -> None:
        """Its first attempt is run again, not fixed by a push."""
        out = next_line(LOST, LOST, LOST, logged(LOST))
        has(out, f"RERUN_JOB: PR #3: recheck e2e (reading-tools): run its job {LOST}")
        same("PUSH" in out, False)

    def test_a_first_attempt_lost_only_in_its_log_is_run_again(self) -> None:
        """The shutdown line is only in the log: annotations of attempt 2, attempt 1.

        Job 146360848641's annotations say only that the operation was canceled;
        the log of 146327730467 has the runner's shutdown line.
        """
        out = next_line(LOST, AGAIN, LOST, logged(LOST))
        has(out, f"RERUN_JOB: PR #3: recheck e2e (reading-tools): run its job {LOST}")
        same("PUSH" in out, False)

    def test_check_ready_reads_the_log_and_is_mergeable(self) -> None:
        """check-ready reads the job and its log, and the run lost only there.

        Neither read needs ``actions: read``; it prints ``act``'s line (one-parse).
        """
        own = own_of(LOST, AGAIN, saved(str(LOST)), logged(LOST))
        code, out = on_pr_3("check-ready", own)
        same(code, 0)
        has(out, f"RERUN_JOB: PR #3: recheck e2e (reading-tools): run its job {LOST}")
        has(" ".join(own.paths), f"actions/jobs/{LOST}/logs")

    def test_a_first_attempt_with_no_shutdown_line_is_a_failure(self) -> None:
        """The same, with a log that has no shutdown line: PUSH."""
        quiet = "".join(logged(LOST).splitlines(keepends=True)[3:])
        has(next_line(LOST, AGAIN, LOST, quiet), "PUSH: PR #3: fix the failed checks")

    def test_a_second_attempt_lost_the_same_way_is_a_failure(self) -> None:
        """Attempt 2 of the job, its runner lost too: PUSH."""
        has(
            next_line(LOST, LOST, AGAIN, logged(LOST)),
            "PUSH: PR #3: fix the failed checks",
        )

    def test_the_real_second_attempt_is_a_failure(self) -> None:
        """Job 146360848641, attempt 2, as GitHub answered it: PUSH."""
        has(
            next_line(AGAIN, AGAIN, AGAIN, logged(AGAIN)),
            "PUSH: PR #3: fix the failed checks",
        )


GONE = "gh: Server Error (HTTP 410)"  # a log past its retention, as gh says it
REFUSED = "gh: Resource not accessible by integration (HTTP 403)"  # no actions: read


def asked_logs(job: int, answer: str) -> tuple[str, Sequence[str]]:
    """Run ``next`` on PR 3 (``own_of``), its job's log gone, and say what was read.

    Args:
        job: the job whose check run (and annotations) is at the head.
        answer: what the job's read gives.

    Returns:
        What ``next`` printed, and the paths of the logs it asked for.
    """
    own = own_of(job, job, answer, GONE)
    out = run_next(cli.main, own)[1]
    return out, [p for p in own.paths if p.endswith("/logs")]


class TestLogWithheld(unittest.TestCase):
    """A job or a log GitHub withholds (410, 403) says nothing of a lost runner."""

    def test_an_expired_log_of_a_first_attempt_is_a_failure(self) -> None:
        """The log of attempt 1 is gone (410): PUSH, as before the log was read."""
        out = next_line(LOST, AGAIN, LOST, GONE)
        has(out, "PUSH: PR #3: fix the failed checks")

    def test_a_refused_log_of_a_first_attempt_is_a_failure(self) -> None:
        """The token may not read the log (403): PUSH."""
        has(next_line(LOST, AGAIN, LOST, REFUSED), "PUSH: PR #3: fix the failed checks")

    def test_a_second_attempt_never_reads_its_log(self) -> None:
        """Attempt 2 with its log read failing is PUSH; its log is not asked for."""
        out, logs = asked_logs(AGAIN, saved(str(AGAIN)))
        has(out, "PUSH: PR #3: fix the failed checks")
        same(logs, [])

    def test_a_cancelled_run_never_reads_its_log(self) -> None:
        """A cancelled first attempt is run again without its log."""
        out, logs = asked_logs(CANCELLED, saved(str(CANCELLED)))
        has(out, f"run its job {CANCELLED} again")
        same(logs, [])

    def test_a_job_that_cannot_be_read_reads_no_log(self) -> None:
        """A job answer that is not one: Unparseable, named, and no log is read."""
        out, logs = asked_logs(LOST, "not json")
        has(out, "RUNS field json held 'not json'")
        same(logs, [])

    def test_a_refused_job_is_a_failure(self) -> None:
        """The token may not read the job (403): its attempt is unknown, PUSH."""
        own = own_of(CANCELLED, CANCELLED, REFUSED, GONE)
        out = run_next(cli.main, own)[1]
        has(out, "PUSH: PR #3: fix the failed checks")

    def test_check_ready_reads_past_a_refused_job(self) -> None:
        """check-ready's token has no ``actions: read``: its verdict reads past it."""
        code, out = on_pr_3("check-ready", own_of(LOST, LOST, REFUSED, REFUSED))
        same((code, out), (0, f"o/r#3: CHECK_RED -> PUSH: {FIX_E2E}\n"))


class TestLogUnread(unittest.TestCase):
    """A failed job whose log was not read, and not withheld, cannot be read."""

    def test_it_is_unparseable(self) -> None:
        """The log is named, not guessed: ``gh`` said it could not read it."""
        note = Note(
            check="e2e (reading-tools)",
            text=saved(f"{AGAIN}-annotations"),
            job=saved(str(LOST)),
            log="gh: Not Found (HTTP 404)",
            repo="o/r",
        )
        same(unread(note, LOST), (kinds.Source.LOGS, "json"))


class TestText(unittest.TestCase):
    """The edge's read of a path whose answer is text."""

    def test_the_text_is_one_object(self) -> None:
        """What ``gh`` printed is the ``text`` of the one object of one page."""
        answer = runner.text(lambda args: f"read {args[-1]}", "a/logs")
        same(json.loads(answer), [{"text": "read a/logs"}])

    def test_a_failed_read_is_what_gh_said(self) -> None:
        """A read that failed is what ``gh`` said, with the path (pitboss#690)."""

        def refused(args: Sequence[str]) -> str:
            """Fail as ``gh`` does on a log that is gone.

            Args:
                args: the arguments of the program.

            Returns:
                Never.

            Raises:
                outcomes.Failure: always.
            """
            raise outcomes.Failure.of(status=1, message="gh: Gone (HTTP 410)")

        same(runner.text(refused, "a/logs"), "gh: a/logs: Gone (HTTP 410)")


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
