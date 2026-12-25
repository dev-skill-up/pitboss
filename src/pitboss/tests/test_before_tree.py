"""Which steps of a workflow file may read the PR's tree (keyword: before-tree)."""

import json
import unittest

from hamcrest import assert_that, equal_to

from pitboss import ended, workflows
from pitboss.bad import Bad
from pitboss.handles import FilesRead, FilesUnread, Note

OWN = "o/r"
FILE = """\
name: c
on: pull_request
jobs:
  one:
    runs-on: ubuntu-24.04
    steps:
    - uses: actions/setup-python@v5  # a pin
      with:
        python-version: '3.13'
    - name: "Fetch tools"
      uses: actions/checkout@v4
      with:
        repository: other/tools
    - name: Build ${{ matrix.x }}
      uses: other/tools/build@v1
    - run: |
        make
        make test
    - name: Theirs
      uses: actions/checkout@v4
      with:
        repository: ${{ github.repository }}
    - name: Own action
      uses: O/R/.github/actions/x@v1
    - name: Local
      uses: ./.github/actions/y
    - id: nothing
  two:
    uses: other/tools/.github/workflows/w.yml@v1
"""


def job_answer(*steps: tuple[str, str]) -> str:
    """The answer for a job on its first attempt.

    Args:
        *steps: each step's name and conclusion.

    Returns:
        The slurped answer.
    """
    rows = [{"name": n, "conclusion": c or None} for n, c in steps]
    return json.dumps([{"run_attempt": 1, "steps": rows}])


EACH = [
    ("Run actions/setup-python@v5", False),
    ("Fetch tools", False),
    ("", False),
    ("Run make", True),
    ("Theirs", True),
    ("Own action", True),
    ("Local", True),
    ("", False),
]
SHOWN = ["Set up python", "Run make"]
TWO = """\
jobs:
  two:
    steps:
      - name: Set up python
        uses: actions/setup-python@v5
      - run: make
"""


# The files read for a pull_request run (keyword: before-tree).
READ = FilesRead(run=json.dumps([{"event": "pull_request"}]), files=(TWO,))
NOTE = Note(check="d", text="[]")  # no files asked for (keyword: before-tree)


def before(*steps: tuple[str, str]) -> bool:
    """Say whether a job of ``TWO`` failed before the tree was read.

    Args:
        *steps: each step's name and conclusion.

    Returns:
        What ``ended.before_tree`` says.
    """
    job = job_answer(*steps)
    return ended.before_tree(
        Note(check="c", text="[]", job=job, repo=OWN, workflows=READ)
    )


class TestSteps(unittest.TestCase):
    """The steps a file writes, the names GitHub shows and what may read the tree."""

    def test_each_step(self) -> None:
        """Only another repository's checkout and action do not read the tree."""
        found = [
            (step.shown, step.reads)
            for job in workflows.jobs_of(FILE, OWN)
            for step in job
        ]
        assert_that(found, equal_to(EACH))


class TestBeforeTree(unittest.TestCase):
    """A failed job's first failed step against the steps of its file."""

    def test_setup_failed(self) -> None:
        """``Set up job`` failing comes before every step."""
        steps = [("Set up job", "failure"), (SHOWN[0], ""), (SHOWN[1], "")]
        assert_that(before(*steps), equal_to(True))

    def test_an_action_of_another_repository_failed(self) -> None:
        """An action of another repository, first, reads no tree: run again."""
        steps = [("Set up job", "success"), (SHOWN[0], "failure"), (SHOWN[1], "")]
        assert_that(before(*steps), equal_to(True))

    def test_a_run_step_failed(self) -> None:
        """A ``run:`` step may read the tree, so its failure is the PR's."""
        steps = [(SHOWN[0], "success"), (SHOWN[1], "failure"), ("Post x", "success")]
        assert_that(before(*steps), equal_to(False))

    def test_names_that_do_not_match(self) -> None:
        """A job whose steps the file does not write is no job of it."""
        assert_that(before(("Pre x", "success"), ("Other", "failure")), equal_to(False))

    def test_no_step_failed(self) -> None:
        """A job with no failed step says nothing of where it failed."""
        steps = [("Set up job", "success"), (SHOWN[0], ""), (SHOWN[1], "")]
        assert_that(before(*steps), equal_to(False))

    def test_a_job_with_no_steps_field_is_bad(self) -> None:
        """A job answer with no ``steps`` is not read as no failed step."""
        note = Note(check="c", text="[]", job="[{}]", repo=OWN, workflows=READ)
        with self.assertRaises(Bad):
            ended.before_tree(note)


class TestUnread(unittest.TestCase):
    """Workflow files that could not be read say nothing, and say why."""

    def test_unread_files_are_said(self) -> None:
        """The check's line names what the read said; its job is not run again."""
        note = Note(check="c", text="[]", job="[{}]", workflows=FilesUnread(why="gone"))
        said = (ended.before_tree(note), ended.unread_files([note, NOTE]))
        assert_that(said[0], equal_to(False))
        assert_that([line.endswith(": gone") for line in said[1]], equal_to([True]))
