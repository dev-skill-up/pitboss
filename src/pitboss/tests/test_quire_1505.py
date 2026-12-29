"""bats-lang/quire#1505 read once by ``act`` and ``check-ready`` (keyword: one-parse).

pitboss#732: the two commands printed two states and two actions for its answers.
"""

import argparse
import contextlib
import io
import json
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, equal_to

from pitboss import briefs, census, cli, pressing, ready

from .real import recorded
from .workflow_answers import NOW

QUIRE = "bats-lang/quire"
ANSWERS = recorded(QUIRE, 1505)
HEAD_1505 = "de83ae4c7a921ef8ef5a03ac8dd4f03173407eb9"
FAILED_1505 = (
    "bats-lang/quire#1505: CHECK_RED -> PUSH: PR #1505: fix the failed checks "
    "canonical-files / canonical-files\n"
)


def answered(args: Sequence[str]) -> str:
    """Answer a call of ``gh`` as GitHub answered it for quire#1505.

    The runners were not read with it: none waits for one.

    Args:
        args: the arguments of ``gh``; the last is the path.

    Returns:
        The recorded answer of the path, and no run of the runners.
    """
    path = args[-1]
    runners = ("actions/runs?status=", "actions/runs?per_page=")
    return "[]" if any(x in path for x in runners) else ANSWERS[path]


class TestQuire1505(unittest.TestCase):
    """bats-lang/quire#1505, as GitHub answered every read on 2026-12-18T21:01Z.

    A draft approved for its e2e run, no run dispatched at its head, whose
    ``canonical-files`` run (50377889530) failed when its runner could not reach
    github.com. ``act`` read it as ``CHECK_RED`` and pushed; ``check-ready`` read it
    as ``DRAFT_NEEDS_E2E`` and printed ``DISPATCH`` (pitboss#730, #732). Read once,
    both print ``CHECK_RED -> PUSH``; an action that moves it is pitboss#733.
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
        line = f"{census.line(QUIRE, state)}: {briefs.brief(state)}\n"
        assert_that((out.getvalue(), line), equal_to((line, FAILED_1505)))

    def test_the_answers_are_the_ticket_s(self) -> None:
        """A draft; its canonical-files job failed at its setup; nothing dispatched."""
        dispatched = "actions/runs?head_sha=" + HEAD_1505
        pull, job, runs = (
            json.loads(ANSWERS[f"repos/{QUIRE}/{path}"])[0]
            for path in (
                "pulls/1505",
                "actions/jobs/155421822598",
                dispatched + "&event=workflow_dispatch&per_page=100",
            )
        )
        steps = job["steps"]
        found = (
            pull["draft"],
            pull["head"]["sha"],
            [step["name"] for step in steps if step["conclusion"] == "failure"],
            runs["workflow_runs"],
        )
        assert_that(found, equal_to((True, HEAD_1505, ["Set up bats"], [])))
