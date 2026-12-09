"""A failure older than an input it read is Outdated; a branch behind updates."""

import unittest
from collections.abc import Sequence

from pitboss import actions, workflows
from pitboss import states as s
from pitboss import handles
from pitboss import kinds
from pitboss.kinds import Action as Verb, Tag

from . import world
from . import patterns as pat

HANDLE = handles.Handle(
    number=3,
    head=world.HEAD,
    branch="branch",
    fixes=[handles.Ref(repo="o/r", number=7)],
    base="main",
)


def read(when: str, url: str | None = world.URL) -> s.PullState | kinds.Unparseable:
    """Parse a PR whose one check failed and whose input changed at a time.

    Args:
        when: when the input's newest commit was made.
        url: the address of the failed run.

    Returns:
        The state.
    """
    return pat.state(
        checks=world.failed(url),
        learned=[
            world.seen("canonical-files", world.commits(when)),
            world.seen("other", world.commits(world.AFTER)),
        ],
    )


def commits_read(kind: Tag, commits: str) -> None:
    """Assert how a PR whose failed check read a branch with some commits is parsed.

    Args:
        kind: the state it is read as.
        commits: the commits answer of the branch.
    """
    learned = [world.seen("canonical-files", commits)]
    pat.state_is(kind, checks=world.failed(), learned=learned)


def outdated(checks: Sequence[str]) -> s.Outdated:
    """A PR with a job that moved and some stale statuses.

    Args:
        checks: the stale statuses.

    Returns:
        The state.
    """
    pr = handles.Handle(number=3, head="h", branch="b", fixes=[])
    jobs = [handles.Job(name="canonical-files", id=88)]
    return s.Outdated(pr=pr, checks=checks, jobs=jobs)


class TestWorkflows(unittest.TestCase):
    """What a workflow file checks out."""

    def test_a_branch_checked_out_as_data_floats(self) -> None:
        """Pinned, supplied and absent refs do not; a repository alone is HEAD."""
        pat.same(
            workflows.floating(world.CHECK_FILE, "o/r"),
            [(world.PROTOTYPE, "main"), ("o/default", "HEAD")],
        )

    def test_the_own_repository_floats_by_its_ref(self) -> None:
        """A checkout of a ref of the PR's own repository is a branch too."""
        pat.same(workflows.floating(world.SELF, "o/r"), [("o/r", "release")])

    def test_a_call_by_repository_names_the_file_and_its_commit(self) -> None:
        """The caller pins the commit of the workflow it calls."""
        found = workflows.called(world.PWA_FILE, "o/r", "sha")
        pat.same(found, [(world.PROTOTYPE, world.CHECK_PATH, "abc")])

    def test_a_call_by_path_is_in_the_same_repository(self) -> None:
        """A local call is of the commit the caller was read at."""
        found = workflows.called(world.SELF, "o/r", "sha")
        pat.same(found, [("o/r", ".github/workflows/other.yml", "sha")])


class TestMoved(unittest.TestCase):
    """The parser."""

    def test_a_run_older_than_its_input_is_outdated(self) -> None:
        """The allowlist changed after the run started: run the job again."""
        found = read(world.AFTER)
        assert isinstance(found, s.Outdated)
        pat.same(
            (found.jobs, found.checks),
            ([handles.Job(name="canonical-files", id=88)], []),
        )
        pat.next_is(found, Verb.RERUN)

    def test_a_run_newer_than_its_input_is_red(self) -> None:
        """The run saw the input as it is: a push fixes it."""
        pat.typed(read(world.BEFORE), Tag.CHECK_RED)

    def test_a_run_with_no_job_address_is_red(self) -> None:
        """Only a job can be run again by itself."""
        pat.typed(read(world.AFTER, url=None), Tag.CHECK_RED)

    def test_a_commit_without_a_date_is_unparseable(self) -> None:
        """A commit that has none is not read."""
        commits_read(Tag.UNPARSEABLE, '[{"commit": {}}]')

    def test_no_commit_leaves_it_red(self) -> None:
        """An input with no commit has not changed."""
        commits_read(Tag.CHECK_RED, "[]")

    def test_the_brief_names_the_job(self) -> None:
        """The brief says which job runs again."""
        pat.briefed(read(world.AFTER), "canonical-files")


class TestRerunJob(unittest.TestCase):
    """The action and its route."""

    def test_a_comment_and_a_job_each_make_a_write(self) -> None:
        """The stale statuses are run by a comment, the moved jobs by REST."""
        done, writes = pat.rerun_of(outdated(["guidelines-lint"]))
        pat.done_with(
            done,
            [(w.do, w.job) for w in writes],
            [(Verb.RERUN, 0), (Verb.RERUN_JOB, 88)],
        )

    def test_a_job_alone_writes_no_comment(self) -> None:
        """No stale status, no comment."""
        _, writes = pat.rerun_of(outdated([]))
        pat.same([w.do for w in writes], [Verb.RERUN_JOB])

    def test_the_route_is_rest(self) -> None:
        """A job is run again by one POST."""
        calls = pat.calls_of(actions.Write(do=Verb.RERUN_JOB, job=88))
        pat.same(calls, [["api", "-X", "POST", "repos/o/r/actions/jobs/88/rerun"]])


GATE = pat.slurp_statuses(
    pat.status_row(
        "adversarial-review",
        "pending",
        description="No adversarial review yet",
        updated_at=world.BEFORE,
    )
)
QUEUE = pat.rules_of("merge_queue")


def behind(**over: object) -> s.PullState | kinds.Unparseable:
    """Parse a PR whose branch is behind its base.

    Args:
        **over: fields of the PR to replace.

    Returns:
        The state.
    """
    return pat.state(mergeable_state="behind", **over)


class TestBehind(unittest.TestCase):
    """A branch behind its base."""

    def test_behind_carries_the_gate_and_updates(self) -> None:
        """The state names the gate, and its action is update-branch."""
        found = behind(statuses=GATE)
        gate = "adversarial-review pending: No adversarial review yet"
        pat.same(found, s.Behind(pr=HANDLE, gate=gate))
        pat.next_is(found, Verb.UPDATE_BRANCH)

    def test_the_brief_says_the_gate(self) -> None:
        """The brief names what the gate says."""
        pat.briefed(behind(statuses=GATE), "No adversarial review yet")
        pat.briefed(behind(), "no gate")

    def test_the_action_writes_update_branch(self) -> None:
        """Behind is updated as a conflict is."""
        done, writes = pat.ran(Verb.UPDATE_BRANCH, behind())
        pat.done_with(done, [w.do for w in writes], [Verb.UPDATE_BRANCH])

    def test_a_merge_queue_updates_the_branch_itself(self) -> None:
        """Under a queue a PR that is behind is not a state of its own."""
        pat.state_is(Tag.QUEUEABLE, mergeable_state="behind", rules=QUEUE)
