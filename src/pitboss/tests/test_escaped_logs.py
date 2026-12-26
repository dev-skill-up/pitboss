"""A failed job's log with terminal escape sequences is read (pitboss#743).

quire#1447's ``check-ready`` (job 160620814369, 2026-12-26) read the log of the
failed ``canonical-files`` (job 160618764470), and ``gh`` refused to print it: the
runner colours the command of each step. The job's answers are GitHub's
(``data/bats-lang/quire/jobs``), read on 2026-12-26; its log is the head of the
step that failed, colours included, and the step's error lines.
"""

import dataclasses
import json
import unittest
from collections.abc import Mapping, Sequence

from pitboss import cli, hub, runner

from . import world
from .cliworld import answers, one_issue, run
from .doubles import Table, fail
from .patterns import has, same
from .real import DATA

AUDIT = "160618764470"  # quire#1447's canonical-files, attempt 1, failed
ALLOW = "--allow-escape-sequences"
# What gh said of that log, in the log of job 160620814369.
ESCAPES = (
    "the response contains terminal escape sequences; "
    "pass --allow-escape-sequences to output it anyway"
)


def saved(name: str) -> str:
    """Read one answer GitHub gave for the job.

    Args:
        name: what follows the job's number in the name of the file.

    Returns:
        Its text.
    """
    return (DATA / "bats-lang" / "quire" / "jobs" / f"{AUDIT}{name}").read_text()


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Guarding:
    """A ``gh`` that prints no escape sequence unless it is asked to allow them.

    Attributes:
        inner: answers each call.
    """

    inner: hub.Runner

    def __call__(self, args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of the program.

        Returns:
            The answer; the call fails when it has an escape sequence, not allowed.
        """
        answer = self.inner(args)
        if "\x1b" in answer and ALLOW not in args:
            fail(1, ESCAPES)
        return answer


def failed_audit() -> Mapping[str, str]:
    """PR 3, approved, whose one failed check is the job, by path.

    Returns:
        The answer for each path.
    """
    rows = json.dumps([{"check_runs": json.loads(saved("-check-run.json"))}])
    return {
        "/annotations": saved("-annotations.json"),
        "/logs": saved("-log.txt"),
        "actions/jobs/": saved(".json"),
        "pulls/3/files": world.files("a"),
        "issues/3/comments": world.comments(world.PLAN_OK, world.review()),
        "issues/7": one_issue(7, "T", "x"),
        **answers(world.pull(), checks=rows),
    }


class TestEscapedLog(unittest.TestCase):
    """The log of a failed job whose text has terminal escape sequences."""

    def test_the_read_gives_the_log(self) -> None:
        """The text is the log as GitHub has it, escape sequences included."""
        log = saved("-log.txt")
        has(log, "\x1b[36;1m")
        answer = runner.text(Guarding(inner=lambda args: log), "a/logs")
        same(answer, json.dumps([{"text": log}]))

    def test_check_ready_names_the_failed_check(self) -> None:
        """check-ready names the check to fix, not a read ``gh`` refused."""
        call = Guarding(inner=Table(answers=failed_audit()))
        fix = "PR #3: fix the failed checks canonical-files / canonical-files"
        same(
            run(cli.main, "check-ready", "o/r", "3", call=call),
            (0, f"o/r#3: CHECK_RED -> PUSH: {fix}\n"),
        )

    def test_the_flag_is_not_given_unasked(self) -> None:
        """A ``gh`` that does not ask for the flag may not know it (2.89.0)."""
        answer = runner.text(lambda args: " ".join(args), "a/logs")
        same(answer, json.dumps([{"text": "api a/logs"}]))
