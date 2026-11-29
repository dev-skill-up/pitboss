"""A failure older than an input it read is Outdated; a branch behind updates."""

import base64
import json
import unittest
from collections.abc import Mapping, Sequence

from hamcrest import assert_that, contains_string, equal_to, instance_of

from pitboss import actions, briefs, hub, learn, machine, workflows
from pitboss import states as s
from pitboss.states import Action as Verb

from . import world
from .doubles import ran

PWA_FILE = """name: canonical-files
on: pull_request
jobs:
  check:
    uses: bats-lang/repository-prototype/.github/workflows/canonical-files-check.yml@abc
    with:
      tools-ref: abc
"""
CHECK_FILE = """name: canonical-files-check
jobs:
  check:
    steps:
      - uses: actions/checkout@v4
        with:
          repository: bats-lang/repository-prototype
          ref: main
          path: main
      - uses: actions/checkout@v4
        with:
          repository: bats-lang/repository-prototype
          ref: ${{ inputs.tools-ref }}
      - name: pinned
        uses: actions/checkout@v4
        with:
          repository: 'o/pinned'
          ref: 0123456789abcdef0123456789abcdef01234567
      - uses: actions/checkout@v4
        with:
          repository: o/default
      - uses: actions/checkout@v4
      - uses: actions/setup-node@v4
        with:
          ref: ignored
"""
SELF = """jobs:
  a:
    steps:
      - uses: actions/checkout@v4
        with:
          ref: 'release'
  b:
    uses: ./.github/workflows/other.yml
"""
BEFORE = "2026-11-29T20:00:00Z"
AFTER = "2026-11-29T20:16:00Z"
URL = "https://github.com/o/r/actions/runs/77/job/88"
PROTOTYPE = "bats-lang/repository-prototype"
CHECK_PATH = ".github/workflows/canonical-files-check.yml"
HANDLE = s.Handle(
    number=3, head=world.HEAD, branch="branch", fixes=[s.Ref(repo="o/r", number=7)]
)


def commits(at: str) -> str:
    """The commits answer of a branch whose newest commit was made at a time.

    Args:
        at: when.

    Returns:
        The slurped answer.
    """
    return json.dumps([{"commit": {"committer": {"date": at}}}])


def failed(url: str | None = URL, started: str = "2026-11-29T20:10:00Z") -> str:
    """One failed check run that started at a time.

    Args:
        url: its address, none for a run that has none.
        started: when it started.

    Returns:
        The slurped answer.
    """
    row = {"id": 1, "name": "canonical-files", "status": "completed"}
    row |= {"conclusion": "failure", "started_at": started}
    return json.dumps(
        [{"check_runs": [{**row, **({"details_url": url} if url else {})}]}]
    )


def read(when: str, url: str | None = URL) -> s.PullState | s.Unparseable:
    """Parse a PR whose one check failed and whose input changed at a time.

    Args:
        when: when the input's newest commit was made.
        url: the address of the failed run.

    Returns:
        The state.
    """
    return world.state(
        checks=failed(url),
        inputs=[("canonical-files", commits(when)), ("other", commits(AFTER))],
    )


def answer(text: str) -> str:
    """A contents answer that holds a file.

    Args:
        text: the file.

    Returns:
        The slurped answer.
    """
    return json.dumps([{"content": base64.b64encode(text.encode()).decode()}])


NAMED_MAIN = ("canonical-files", commits(AFTER))
NAMED_HEAD = ("canonical-files", commits(BEFORE))
RUN = [{"path": ".github/workflows/cf.yml@refs/heads/x", "head_sha": "s"}]
LEARNED = {
    "actions/runs/77": json.dumps(RUN),
    "contents/.github/workflows/cf.yml": answer(PWA_FILE),
    f"contents/{CHECK_PATH}": answer(CHECK_FILE),
    "commits/main": commits(AFTER),
    "commits/HEAD": commits(BEFORE),
}


def table(answers: Mapping[str, str]) -> "learn.Get":
    """A reader of REST paths that answers from a table, and says what it was asked.

    Args:
        answers: the answer for each path it contains.

    Returns:
        The reader.
    """

    def get(path: str) -> str:
        """Read one path.

        Args:
            path: the path.

        Returns:
            The answer.
        """
        return next((v for k, v in answers.items() if k in path), "[]")

    return get


class TestWorkflows(unittest.TestCase):
    """What a workflow file checks out."""

    def test_a_branch_checked_out_as_data_floats(self) -> None:
        """Pinned, supplied and absent refs do not; a repository alone is HEAD."""
        assert_that(
            workflows.floating(CHECK_FILE, "o/r"),
            equal_to(
                [
                    (PROTOTYPE, "main"),
                    ("o/default", "HEAD"),
                ]
            ),
        )

    def test_the_own_repository_floats_by_its_ref(self) -> None:
        """A checkout of a ref of the PR's own repository is a branch too."""
        assert_that(workflows.floating(SELF, "o/r"), equal_to([("o/r", "release")]))

    def test_a_call_by_repository_names_the_file_and_its_commit(self) -> None:
        """The caller pins the commit of the workflow it calls."""
        found = workflows.called(PWA_FILE, "o/r", "sha")
        assert_that(found, equal_to([(PROTOTYPE, CHECK_PATH, "abc")]))

    def test_a_call_by_path_is_in_the_same_repository(self) -> None:
        """A local call is of the commit the caller was read at."""
        found = workflows.called(SELF, "o/r", "sha")
        assert_that(found, equal_to([("o/r", ".github/workflows/other.yml", "sha")]))


class TestMoved(unittest.TestCase):
    """The parser."""

    def test_a_run_older_than_its_input_is_outdated(self) -> None:
        """The allowlist changed after the run started: run the job again."""
        found = read(AFTER)
        assert isinstance(found, s.Outdated)
        assert_that(found.jobs, equal_to([s.Job(name="canonical-files", id=88)]))
        assert_that(found.checks, equal_to([]))
        assert_that(machine.next_rule(found).do, equal_to(Verb.RERUN))  # noqa: SLD801

    def test_a_run_newer_than_its_input_is_red(self) -> None:
        """The run saw the input as it is: a push fixes it."""
        assert_that(read(BEFORE), instance_of(s.CheckRed))

    def test_a_run_with_no_job_address_is_red(self) -> None:
        """Only a job can be run again by itself."""
        assert_that(read(AFTER, url=None), instance_of(s.CheckRed))

    def test_a_commit_without_a_date_is_unparseable(self) -> None:
        """A commit that has none is not read."""
        found = world.state(  # noqa: SLD801
            checks=failed(), inputs=[("canonical-files", '[{"commit": {}}]')]
        )
        assert_that(found, instance_of(s.Unparseable))  # noqa: SLD801

    def test_no_commit_leaves_it_red(self) -> None:
        """An input with no commit has not changed."""
        found = world.state(  # noqa: SLD801
            checks=failed(), inputs=[("canonical-files", "[]")]
        )  # noqa: SLD801
        assert_that(found, instance_of(s.CheckRed))  # noqa: SLD801

    def test_the_brief_names_the_job(self) -> None:
        """The brief says which job runs again."""
        assert_that(briefs.brief(read(AFTER)), contains_string("canonical-files"))


class TestLearn(unittest.TestCase):
    """The edge's reading of a failed run's inputs."""

    def test_a_failed_run_gives_the_commits_of_each_branch_it_read(self) -> None:
        """The run's file, the file it calls, then the branch."""
        found = learn.inputs(table(LEARNED), "o/r", failed())
        assert_that(found, equal_to([NAMED_MAIN, NAMED_HEAD]))

    def test_a_workflow_that_calls_itself_is_read_to_a_depth(self) -> None:
        """The reading stops, with what it found at each level."""
        get = table({"contents": answer(SELF)})
        found = learn.floats(get, "o/r", ("o/r", ".github/workflows/a.yml", "r"), 1)
        assert_that(found, equal_to([("o/r", "release")] * 2))

    def test_a_green_run_or_one_without_a_job_reads_nothing(self) -> None:
        """Only a failed run of an Actions job is read."""
        get = table({})
        assert_that(
            learn.inputs(get, "o/r", world.checks(("ci", "completed", "success"))),
            equal_to([]),
        )
        assert_that(learn.inputs(get, "o/r", failed(url=None)), equal_to([]))


class TestRerunJob(unittest.TestCase):
    """The action and its route."""

    def test_a_comment_and_a_job_each_make_a_write(self) -> None:
        """The stale statuses are run by a comment, the moved jobs by REST."""
        state = s.Outdated(
            pr=s.Handle(number=3, head="h", branch="b", fixes=[]),  # noqa: SLD801
            checks=["guidelines-lint"],
            jobs=[s.Job(name="canonical-files", id=88)],  # noqa: SLD801
        )
        done, writes = ran(Verb.RERUN, state)  # noqa: SLD801
        assert_that(done, instance_of(actions.Done))  # noqa: SLD801
        assert_that(  # noqa: SLD801
            [(w.do, w.job) for w in writes],
            equal_to([(Verb.RERUN, 0), (Verb.RERUN_JOB, 88)]),
        )

    def test_a_job_alone_writes_no_comment(self) -> None:
        """No stale status, no comment."""
        state = s.Outdated(
            pr=s.Handle(number=3, head="h", branch="b", fixes=[]),  # noqa: SLD801
            checks=[],
            jobs=[s.Job(name="canonical-files", id=88)],  # noqa: SLD801
        )
        _, writes = ran(Verb.RERUN, state)  # noqa: SLD801
        assert_that([w.do for w in writes], equal_to([Verb.RERUN_JOB]))

    def test_the_route_is_rest(self) -> None:
        """A job is run again by one POST."""
        calls: list[list[str]] = []

        def run(args: Sequence[str]) -> str:
            """Record a call.

            Args:
                args: the arguments.

            Returns:
                Nothing.
            """
            calls.append(list(args))
            return ""

        hub.Github(_repo="o/r", _run=run).write(
            actions.Write(do=Verb.RERUN_JOB, job=88)
        )
        assert_that(
            calls, equal_to([["api", "-X", "POST", "repos/o/r/actions/jobs/88/rerun"]])
        )


GATE = json.dumps(
    [
        {
            "statuses": [
                {
                    "id": 1,
                    "context": "adversarial-review",
                    "state": "pending",
                    "description": "No adversarial review yet",
                    "updated_at": BEFORE,
                }
            ]
        }
    ]
)
QUEUE = json.dumps([[{"type": "merge_queue"}]])  # noqa: SLD801


class TestBehind(unittest.TestCase):
    """A branch behind its base."""

    def test_behind_carries_the_gate_and_updates(self) -> None:
        """The state names the gate, and its action is update-branch."""
        found = world.state(mergeable_state="behind", statuses=GATE)  # noqa: SLD801
        assert_that(
            found,
            equal_to(
                s.Behind(
                    pr=HANDLE,
                    gate="adversarial-review pending: No adversarial review yet",
                )
            ),
        )
        assert_that(machine.next_rule(found).do, equal_to(Verb.UPDATE_BRANCH))

    def test_the_brief_says_the_gate(self) -> None:
        """The brief names what the gate says."""
        found = world.state(mergeable_state="behind", statuses=GATE)  # noqa: SLD801
        assert_that(  # noqa: SLD801
            briefs.brief(found), contains_string("No adversarial review yet")
        )  # noqa: SLD801
        bare = world.state(mergeable_state="behind")
        assert_that(briefs.brief(bare), contains_string("no gate"))

    def test_the_action_writes_update_branch(self) -> None:
        """Behind is updated as a conflict is."""
        found = world.state(mergeable_state="behind")
        done, writes = ran(Verb.UPDATE_BRANCH, found)
        assert_that(done, instance_of(actions.Done))  # noqa: SLD801
        assert_that(
            [w.do for w in writes], equal_to([Verb.UPDATE_BRANCH])
        )  # noqa: SLD801

    def test_a_merge_queue_updates_the_branch_itself(self) -> None:
        """Under a queue a PR that is behind is not a state of its own."""
        found = world.state(mergeable_state="behind", rules=QUEUE)
        assert_that(found, instance_of(s.Queueable))  # noqa: SLD801
