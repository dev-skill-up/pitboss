"""bats-lang/quire#1505 read once by ``act`` and ``check-ready`` (keyword: one-parse).

pitboss#732: the two commands printed two states and two actions for its answers.
pitboss#733 (keyword: before-tree): its ``canonical-files`` job failed at ``Set up
bats``, which its workflow runs before any step that reads the PR's tree, so the job
is run again by itself, once. The same failure in a workflow that checks the PR's
tree out first, as quire's own check.yml does before ``Set up bats``, is the PR's.
"""

import argparse
import base64
import contextlib
import io
import json
import unittest
from collections.abc import Mapping, Sequence

from hamcrest import assert_that, contains_string, equal_to

from pitboss import briefs, census, cli, pressing, ready, runner
from pitboss.bad import failed

from .real import recorded
from .shapes import answer
from .workflow_answers import NOW

QUIRE = "bats-lang/quire"
ANSWERS = recorded(QUIRE, 1505)
HEAD_1505 = "de83ae4c7a921ef8ef5a03ac8dd4f03173407eb9"
JOB = f"repos/{QUIRE}/actions/jobs/155421822598"
CALLED = (
    "repos/bats-lang/repository-prototype/contents/.github/workflows/"
    "canonical-files-check.yml?ref=f357d1a8c4f36f43ca294bd010fb4c6fd9212b68"
)
# The called workflow's tools checkout; without it, the PR's (keyword: before-tree).
TOOLS = (
    "          repository: bats-lang/repository-prototype\n"
    "          ref: ${{ inputs.tools-ref }}\n"
)
# The job run again, as the end of both lines says it (keyword: before-tree).
AGAIN_1505 = "run its job 155421822598 again\n"
# The steps of that job as GitHub answered them, each name and conclusion.
STEPS = [(s["name"], s["conclusion"]) for s in json.loads(ANSWERS[JOB])[0]["steps"]]
GONE = "Not Found (HTTP 404)"
NOTES = f"repos/{QUIRE}/check-runs/155421822598/annotations"
RUN = f"repos/{QUIRE}/actions/runs/50377889530"
FILES = f"repos/{QUIRE}/pulls/1505/files"
LOST = "The hosted runner lost communication with the server."
FAILED_1505 = (
    "bats-lang/quire#1505: CHECK_RED -> PUSH: PR #1505: fix the failed checks "
    "canonical-files / canonical-files\n"
)


def answering(changed: Mapping[str, str]) -> runner.Runner:
    """Answer ``gh`` as GitHub answered it for quire#1505, some answers changed.

    Args:
        changed: the answers that replace the recorded ones, by path.

    Returns:
        A ``gh``; the runners were not read with the recording, none waits.
    """
    every = {**ANSWERS, **changed}

    def answered(args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of ``gh``; the last is the path.

        Returns:
            The recorded answer of the path, and no run of the runners.
        """
        path = args[-1]
        return "[]" if "actions/runs?status=" in path else every[path]

    return answered


def both(changed: Mapping[str, str]) -> tuple[str, str]:
    """Read quire#1505 with ``act``'s reading and with ``check-ready``.

    Args:
        changed: the answers that replace the recorded ones, by path.

    Returns:
        The line ``check-ready`` prints and the line of ``act``'s state.
    """
    answered = answering(changed)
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
    return out.getvalue(), f"{census.line(QUIRE, state)}: {briefs.brief(state)}\n"


def run_again(said: tuple[str, str]) -> tuple[bool, str, bool]:
    """Say whether both lines are one, their action, and whether it is the job's.

    Args:
        said: what ``both`` gives.

    Returns:
        Whether the lines agree, the action and whether job 155421822598 is named.
    """
    printed, line = said
    action = line.split(" -> ")[1].split(":")[0]
    return printed == line, action, line.endswith(AGAIN_1505)


def changing(at: str, **fields: object) -> Mapping[str, str]:
    """Change some fields of an object GitHub answered for quire#1505.

    Args:
        at: its path.
        **fields: the fields' values.

    Returns:
        The answer, by path.
    """
    return {at: json.dumps([{**json.loads(ANSWERS[at])[0], **fields}])}


def stepped(steps: Sequence[tuple[str, str]]) -> Mapping[str, str]:
    """Give the failed job of quire#1505 other steps.

    Args:
        steps: each name and conclusion, in order.

    Returns:
        The answer for the job, by path.
    """
    rows = [{"name": name, "conclusion": said} for name, said in steps]
    return changing(JOB, steps=rows)


def recalled(there: str, wanted: str) -> Mapping[str, str]:
    """Change one place of the workflow quire#1505's run calls.

    Args:
        there: the text, which the file has once.
        wanted: what is in its place.

    Returns:
        The answer for the file, by path.
    """
    text = base64.b64decode(json.loads(ANSWERS[CALLED])[0]["content"]).decode()
    assert_that(text.count(there), equal_to(1))
    return {CALLED: answer(text.replace(there, wanted))}


def edited(name: str) -> Mapping[str, str]:
    """Add a file to the files quire#1505 changes.

    Args:
        name: the file.

    Returns:
        The answer for its files, by path.
    """
    pages = json.loads(ANSWERS[FILES])
    pages[0].append({**pages[0][0], "filename": name})
    return {FILES: json.dumps(pages)}


class TestQuire1505(unittest.TestCase):
    """bats-lang/quire#1505, as GitHub answered every read on 2026-12-18T21:01Z.

    A draft approved for its e2e run, no run dispatched at its head, whose
    ``canonical-files`` run (50377889530) failed when its runner could not reach
    github.com. ``act`` read it as ``CHECK_RED`` and pushed; ``check-ready`` read it
    as ``DRAFT_NEEDS_E2E`` and printed ``DISPATCH`` (pitboss#730, #732).
    """

    def test_act_and_check_ready_print_one_line(self) -> None:
        """Both commands run the job again: its file checks out only the tools."""
        assert_that(run_again(both({})), equal_to((True, "RERUN_JOB", True)))

    def test_the_tree_checked_out_first_is_the_pr_s(self) -> None:
        """A checkout of the PR before ``Set up bats`` makes its failure the PR's."""
        own = recalled(TOOLS, "")
        assert_that(both(own), equal_to((FAILED_1505, FAILED_1505)))

    def test_a_second_attempt_is_the_pr_s(self) -> None:
        """Run again once: a second attempt that fails the same way is CHECK_RED."""
        second = changing(JOB, run_attempt=2)
        assert_that(both(second), equal_to((FAILED_1505, FAILED_1505)))

    def test_a_file_not_read_is_not_the_pr_s(self) -> None:
        """A run or a workflow file gh refused to read: said as unread, no PUSH."""
        for path, said in ((RUN, "Bad Gateway (HTTP 502)"), (CALLED, GONE)):
            with self.subTest(path):
                found = both({path: failed(path, f"gh: {said}")})
                action = run_again(found)[:2]
                assert_that(action, equal_to((True, "READ_REFUSED")))
                assert_that(found[1], contains_string(f"path={path}, said={said}"))

    def test_a_file_that_is_no_text_is_not_the_pr_s(self) -> None:
        """A workflow file whose content is not base64 cannot be read: no PUSH."""
        found = both({CALLED: json.dumps([{"content": "a"}])})
        assert_that(run_again(found)[:2], equal_to((True, "FILE_BUG")))
        assert_that(found[1], contains_string("source=WORKFLOW, field=content"))

    def test_a_job_that_failed_as_it_was_set_up_is_run_again(self) -> None:
        """The answer with only ``Set up job``, failed, and ``Complete job``."""
        only = stepped([("Set up job", "failure"), ("Complete job", "success")])
        assert_that(run_again(both(only)), equal_to((True, "RERUN_JOB", True)))

    def test_a_hook_of_the_tools_that_failed_is_run_again(self) -> None:
        """``Pre Set up bats`` failed, so no step of the file ran."""
        rest = [(name, "skipped") for name, _ in STEPS[1:-2]]
        hook = [STEPS[0], ("Pre Set up bats", "failure"), *rest, *STEPS[-2:]]
        assert_that(run_again(both(stepped(hook))), equal_to((True, "RERUN_JOB", True)))

    def test_a_step_skipped_before_the_failure_did_not_run(self) -> None:
        """A ``run:`` step before the checkout: skipped, run again; run, the PR's."""
        steps = "    steps:\n"
        file = recalled(steps, f"{steps}      - name: Plan\n        run: ./plan\n")
        for said, wanted in (("skipped", "RERUN_JOB"), ("success", "PUSH")):
            with self.subTest(said):
                ran = stepped([STEPS[0], ("Plan", said), *STEPS[1:]])
                found = run_again(both({**file, **ran}))
                assert_that(found[:2], equal_to((True, wanted)))

    def test_a_lost_runner_on_the_draft_is_run_again(self) -> None:
        """A lost runner of an approved draft's job is run again, not dispatched past.

        The draft path passes over a job to run again for any cause that ends a run
        with no verdict (keyword: before-tree), a lost runner (pitboss#595) too.
        """
        said = json.loads(ANSWERS[NOTES])
        said[0].append({"message": LOST})
        lost = {NOTES: json.dumps(said)}
        assert_that(run_again(both(lost)), equal_to((True, "RERUN_JOB", True)))

    def test_a_run_of_another_event_is_the_pr_s(self) -> None:
        """Only a ``pull_request`` run is read by where its job failed: CHECK_RED."""
        dispatched = changing(RUN, event="workflow_dispatch")
        assert_that(run_again(both(dispatched)), equal_to((True, "PUSH", False)))
        assert_that(both(dispatched), equal_to((FAILED_1505, FAILED_1505)))

    def test_a_file_not_read_of_another_event_is_the_pr_s(self) -> None:
        """Dependabot's own run has no workflow file to read (404): CHECK_RED."""
        path = "dynamic/dependabot/dependabot-updates"
        at = f"repos/{QUIRE}/contents/{path}?ref={HEAD_1505}"
        gone = {at: failed(at, f"gh: {GONE}")}
        for event in ("dynamic", "workflow_dispatch"):
            with self.subTest(event):
                run = changing(RUN, event=event, path=path)
                assert_that(both({**run, **gone}), equal_to((FAILED_1505, FAILED_1505)))

    def test_a_pr_that_edits_its_workflow_is_the_pr_s(self) -> None:
        """A PR that changes its workflow file may break ``Set up bats``: CHECK_RED."""
        own = edited(".github/workflows/canonical-files.yml")
        assert_that(run_again(both(own)), equal_to((True, "PUSH", False)))
        assert_that(both(own), equal_to((FAILED_1505, FAILED_1505)))

    def test_an_edit_of_another_workflow_is_run_again(self) -> None:
        """A workflow file the run did not read cannot break it: run again."""
        own = edited(".github/workflows/check.yml")
        assert_that(run_again(both(own)), equal_to((True, "RERUN_JOB", True)))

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
