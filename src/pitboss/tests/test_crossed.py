"""A failure that a file of another repository causes, and the edge's reading of it."""

import base64
import json
import unittest
from collections.abc import Mapping

from pitboss import briefs, learn
from pitboss import states as s
from pitboss import kinds
from pitboss.kinds import Tag

from . import world
from . import patterns as pat
from .patterns import has, typed, same
from .rulings import waits_on

LIST_PATH = "tools/pin-audit/allowlist.txt"


WORKFLOW_PATH = ".github/workflows/check.yml"


def tree(*paths: str) -> str:
    """The tree answer of a branch that holds files.

    Args:
        *paths: the files.

    Returns:
        The slurped answer.
    """
    return json.dumps([{"tree": [{"path": p} for p in paths]}])


def answer(text: str) -> str:
    """A contents answer that holds a file.

    Args:
        text: the file.

    Returns:
        The slurped answer.
    """
    return json.dumps([{"content": base64.b64encode(text.encode()).decode()}])


RUN = [{"path": ".github/workflows/cf.yml@refs/heads/x", "head_sha": "s"}]


LEARNED = {
    "actions/runs/77": json.dumps(RUN),
    "contents/.github/workflows/cf.yml": answer(world.PWA_FILE),
    f"contents/{world.CHECK_PATH}": answer(world.CHECK_FILE),
    "commits/main": world.commits(world.AFTER),
    "commits/HEAD": world.commits(world.BEFORE),
    "git/trees/main": tree(LIST_PATH),
    "git/trees/HEAD": tree("x"),
    "git/trees/h": tree(WORKFLOW_PATH),
    "check-runs/1/annotations": world.NOTES,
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


def cross(
    there: str, own: str, when: str = world.BEFORE
) -> s.PullState | kinds.Unparseable:
    """Parse a PR whose failed check read a branch of another repository.

    Args:
        there: the tree of that branch.
        own: the tree of the PR's head.
        when: when that branch last changed.

    Returns:
        The state.
    """
    return pat.state(
        checks=world.failed(),
        learned=[world.seen("canonical-files", world.commits(when), there, own)],
    )


class TestCrossRepo(unittest.TestCase):
    """A failure that a file of another repository causes."""

    def test_a_file_only_the_other_branch_has_is_the_cause(self) -> None:
        """The failed line names a file of the input, which the PR does not have."""
        found = cross(tree(LIST_PATH, WORKFLOW_PATH), tree(WORKFLOW_PATH))
        assert isinstance(found, s.CrossRepo)
        [cause] = found.causes
        same(
            (cause.check, cause.repo, cause.path),
            ("canonical-files", world.PROTOTYPE, LIST_PATH),
        )
        waits_on(found, kinds.Awaited.OTHER_REPOSITORY)
        has(briefs.brief(found), f"{LIST_PATH} of {world.PROTOTYPE}")

    def test_a_file_the_pr_has_is_the_prs(self) -> None:
        """A path both have is not the other repository's: a push fixes it."""
        typed(cross(tree(LIST_PATH), tree(LIST_PATH)), Tag.CHECK_RED)

    def test_a_failure_with_no_such_file_is_red(self) -> None:
        """Nothing in the other branch is named."""
        typed(cross(tree("other.txt"), tree()), Tag.CHECK_RED)

    def test_a_stale_job_is_rerun_not_briefed(self) -> None:
        """The other repository already changed since the run: run it again."""
        found = cross(tree(LIST_PATH), tree(), world.AFTER)
        typed(found, Tag.OUTDATED)

    def test_a_tree_that_is_not_one_is_unparseable(self) -> None:
        """An answer with no files is not read."""
        typed(cross("[1]", tree()), kinds.Unparseable)


def first() -> tuple[str, str, str, str]:
    """What the prototype branch gives.

    Returns:
        The repository, its commits, its tree and the PR's tree.
    """
    return (
        world.PROTOTYPE,
        world.commits(world.AFTER),
        tree(LIST_PATH),
        tree(WORKFLOW_PATH),
    )


def second() -> tuple[str, str, str, str]:
    """What the default branch gives.

    Returns:
        The repository, its commits, its tree and the PR's tree.
    """
    return ("o/default", world.commits(world.BEFORE), tree("x"), tree(WORKFLOW_PATH))


class TestLearn(unittest.TestCase):
    """The edge's reading of a failed run's inputs."""

    def test_a_failed_run_gives_the_commits_of_each_branch_it_read(self) -> None:
        """The run's file, the file it calls, then the branch."""
        found = learn.inputs(table(LEARNED), "o/r", "h", world.failed())
        shown = [(i.repo, i.commits, i.tree, i.own) for i in found]
        same(shown, [first(), second()])

    def test_a_workflow_that_cannot_be_read_leaves_the_check_alone(self) -> None:
        """A file that is not a file says nothing of what the run read."""
        get = table(
            {**LEARNED, f"contents/{world.CHECK_PATH}": "gh: Not Found (HTTP 404)"}
        )
        same(learn.inputs(get, "o/r", "h", world.failed()), [])

    def test_a_workflow_that_calls_itself_is_read_to_a_depth(self) -> None:
        """The reading stops, with what it found at each level."""
        get = table({"contents": answer(world.SELF)})
        found = learn.floats(get, "o/r", ("o/r", ".github/workflows/a.yml", "r"), 1)
        same(found, [("o/r", "release")] * 2)

    def test_a_green_run_or_one_without_a_job_reads_nothing(self) -> None:
        """Only a failed run of an Actions job is read."""
        get = table({})
        same(
            learn.inputs(get, "o/r", "h", world.checks(("ci", "completed", "failure"))),
            [],
        )
        same(learn.inputs(get, "o/r", "h", world.failed(url=None)), [])
