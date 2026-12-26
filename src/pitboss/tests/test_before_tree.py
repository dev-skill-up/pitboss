"""Which steps of a workflow file may read the PR's tree (keyword: before-tree)."""

import dataclasses
import json
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, equal_to

from pitboss import ended, learn, workflows
from pitboss.bad import Bad
from pitboss.handles import FilesRead, FilesUnread, Note
from pitboss.kinds import Source

from . import noted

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
    ("Build ${{ matrix.x }}", False),
    ("Run make", True),
    ("Theirs", True),
    ("Own action", True),
    ("Local", True),
    ("", True),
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


# A job whose first step an ``if:`` may skip (keyword: before-tree).
PLANNED = """\
jobs:
  planned:
    steps:
      - name: Plan
        if: false
        run: make plan
      - uses: other/tools@v1
      - run: make
"""
# A job in a container, whose last step has the name of a hook.
CONTAINED = """\
jobs:
  contained:
    container: alpine:3
    steps:
      - uses: docker://alpine:3
      - name: Post it
        run: make
"""
ENDED = [("Stop containers", "success"), ("Complete job", "success")]
# A job of an action of another repository and one of the PR's own.
HOOKED = "jobs:\n one:\n  steps:\n  - uses: other/tools@v1\n  - uses: o/r/x@v1\n"
# Steps whose own words do not say that they leave the PR's tree alone, each under
# ``steps:`` (keyword: before-tree).
UNSAID = {
    "a quoted key": "- 'run': make",
    "an alias": "- uses: *tools",
    "a merged mapping": "- <<: *tools\n  uses: other/tools@v1",
    "a mapping on one line": "- {uses: other/tools@v1}",
    "no key": "-",
    "an expression": "- uses: ${{ matrix.tool }}",
    "a local action with a ref": "- uses: ./.github/actions/x@v1",
    "a checkout of a repository by an alias": (
        "- uses: actions/checkout@v4\n  with:\n    repository: *tools"
    ),
    "a checkout of an empty repository": (
        "- uses: actions/checkout@v4\n  with:\n    repository: ''"
    ),
    "a checkout with its inputs on one line": (
        "- uses: actions/checkout@v4\n  with: {repository: other/tools}"
    ),
}
# Steps that say they leave it alone, however they are laid out.
SAID = {
    "an image": "- uses: docker://alpine:3",
    "a dash on its own line": "-\n  uses: other/tools@v1",
    "more spaces after the dash": "-   uses: other/tools@v1",
    "a comment first": "- # why\n  uses: other/tools@v1",
    "a quoted value": "- uses: 'other/tools@v1'  # a pin",
    "a value on the next line": "- uses:\n    other/tools@v1",
}
# A script that writes a workflow: its text is no step (keyword: before-tree).
SCRIPT = """\
jobs:
  writes:
    steps:
    - uses: other/tools@v1
    - name: Write
      run: |

        steps:
          - run: inner

        cat <<END
        steps:
        END
    - uses: other/last@v1
"""


# The files read for a pull_request run (keyword: before-tree).
READ = FilesRead(run=json.dumps([{"event": "pull_request"}]), files=(TWO,), own=())


def steps_in(items: str) -> Sequence[tuple[str, bool]]:
    """Read the steps of a file of one job.

    Args:
        items: the items under its ``steps:``, their dashes at the first column.

    Returns:
        The name GitHub shows for each and whether it may read the PR's tree.
    """
    return [(step.shown, step.reads) for job in noted.jobs_in(items) for step in job]


def before(*steps: tuple[str, str], file: str = TWO) -> bool:
    """Say whether a job of a file failed before the tree was read.

    Args:
        *steps: each step's name and conclusion.
        file: the workflow file, ``TWO`` unless given.

    Returns:
        What ``ended.before_tree`` says.
    """
    job = job_answer(*steps)
    read = dataclasses.replace(READ, files=(file,))
    return ended.before_tree(
        Note(check="c", text="[]", job=job, repo=OWN, workflows=read), ()
    )


def unread(event: str) -> FilesRead | FilesUnread:
    """Read the files of a run of an event, whose workflow file cannot be read.

    Args:
        event: the event.

    Returns:
        What the edge keeps.
    """
    run = json.dumps([{"event": event, "path": "w.yml", "head_sha": "h"}])
    row = {"details_url": "https://github.com/o/r/actions/runs/7/job/8"}
    return learn.files_of(lambda path: run if "/runs/" in path else "x", OWN, row)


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

    def test_a_step_leaves_the_tree_alone_only_when_it_says_so(self) -> None:
        """However it is laid out; one whose lines do not say may read it."""
        for each, wanted in ((UNSAID, True), (SAID, False)):
            for why, items in each.items():
                with self.subTest(why):
                    found = [reads for _, reads in steps_in(items)]
                    assert_that(found, equal_to([wanted]))

    def test_a_steps_line_in_a_script_is_no_job(self) -> None:
        """A ``steps:`` line of a ``run: |`` block is the script's text."""
        shown = [[s.shown for s in job] for job in workflows.jobs_of(SCRIPT, OWN)]
        wanted = [["Run other/tools@v1", "Write", "Run other/last@v1"]]
        assert_that(shown, equal_to(wanted))

    def test_a_block_s_name_is_its_first_line_with_text(self) -> None:
        """A blank first line is passed over, and a block's quotes are its own."""
        found = steps_in("- run: |\n\n    echo 'a' # b\n    make\n- run: make")
        assert_that(found, equal_to([("Run echo 'a' # b", True), ("Run make", True)]))

    def test_an_empty_block_is_a_step_with_no_name(self) -> None:
        """``run: |`` with nothing under it is read, not an error."""
        for mark in ("|", ">-", "|2+  # why", "&script |"):
            with self.subTest(mark):
                found = steps_in(f"- run: {mark}\n- uses: other/tools@v1")
                wanted = [("", True), ("Run other/tools@v1", False)]
                assert_that(found, equal_to(wanted))

    def test_a_steps_key_with_nothing_under_it_has_no_step(self) -> None:
        """``steps:`` with no item is no job to match, not an error."""
        for text in ("", "jobs:", "jobs:\n a:\n  steps:", "jobs:\n a:\n  steps: *b"):
            with self.subTest(text):
                assert_that(workflows.jobs_of(text, OWN), equal_to([]))

    def test_a_called_workflow_in_a_script_is_not_called(self) -> None:
        """A ``uses:`` line of a script names no workflow to read."""
        line = "uses: ./.github/workflows/w.yml"
        text = f"jobs:\n  a:\n    {line}\n    x: |\n      {line}2\n"
        wanted = [(OWN, ".github/workflows/w.yml", "h")]
        assert_that(workflows.called(text, OWN, "h"), equal_to(wanted))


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

    def test_setup_failed_with_no_other_step_listed(self) -> None:
        """No step began, so there is none to match with a job of the file."""
        steps = [("Set up job", "failure"), ("Complete job", "success")]
        assert_that(before(*steps), equal_to(True))

    def test_a_step_that_was_skipped_did_not_run(self) -> None:
        """A ``run:`` step GitHub skipped before the failure read nothing."""
        tail = [("Run other/tools@v1", "failure"), ("Run make", "skipped")]
        for said, wanted in (("skipped", True), ("success", False)):
            with self.subTest(said):
                steps = [("Set up job", "success"), ("Plan", said), *tail]
                assert_that(before(*steps, file=PLANNED), equal_to(wanted))

    def test_a_hook_that_failed_is_its_step_s(self) -> None:
        """``Pre X`` runs before the first step, and may read what ``X`` may."""
        rest = [("Run other/tools@v1", "skipped"), ("Run o/r/x@v1", "skipped")]
        for hook, wanted in (
            ("Pre Run other/tools@v1", True),
            ("Pre Run o/r/x@v1", False),
            ("Pre of no step", False),
        ):
            with self.subTest(hook):
                steps = [(hook, "failure"), *rest]
                assert_that(before(*steps, file=HOOKED), equal_to(wanted))

    def test_github_s_own_steps_are_none_of_the_file_s(self) -> None:
        """What GitHub runs before a job's steps reads no tree, but for its image."""
        rest = [("Run alpine:3", "skipped"), ("Post it", "skipped"), *ENDED]
        for name, wanted in (
            ("Initialize containers", True),
            ("Pull alpine:3", True),
            ("Build other/tools/sub@v1", True),
            ("Build o/r/sub@v1", False),
            ("Build the audit", False),
        ):
            with self.subTest(name):
                steps = [("Set up job", "success"), (name, "failure"), *rest]
                assert_that(before(*steps, file=CONTAINED), equal_to(wanted))

    def test_a_step_named_as_a_hook_is_the_file_s(self) -> None:
        """A file's ``Post it`` is matched, and is a step like any other."""
        image = ("Run docker://alpine:3", "failure")
        for steps, wanted in (
            ([image, ("Post it", "skipped"), *ENDED], True),
            ([image, *ENDED], False),
            ([("Run alpine:3", "success"), ("Post it", "failure"), *ENDED], False),
        ):
            with self.subTest(steps[1]):
                assert_that(before(*steps, file=CONTAINED), equal_to(wanted))

    def test_a_name_with_an_expression_is_any_text(self) -> None:
        """A matrix job's step is matched by what is written around it."""
        file = PLANNED.replace("name: Plan", "name: Plan ${{ matrix.x }} it")
        tail = [("Run other/tools@v1", "failure"), ("Run make", "skipped")]
        for name, wanted in (("Plan 3 it", True), ("Plan 3", False)):
            with self.subTest(name):
                found = before((name, "skipped"), *tail, file=file)
                assert_that(found, equal_to(wanted))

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

    def test_files_not_read_are_bad(self) -> None:
        """Files not asked for, or not read, do not say that the PR failed it."""
        for files, said in (
            (None, (Source.RUNS, "workflows", None)),
            (unread("pull_request"), (Source.WORKFLOW, "json", "x")),
        ):
            with self.subTest(said[1]):
                note = Note(check="c", text="[]", repo=OWN, workflows=files)
                with self.assertRaises(Bad) as caught:
                    ended.before_tree(note, ())
                assert_that(caught.exception.args, equal_to(said))

    def test_files_of_another_event_are_not_needed(self) -> None:
        """A run of another event is the PR's failure, its files read or not."""
        note = Note(check="c", text="[]", repo=OWN, workflows=unread("dynamic"))
        assert_that(ended.before_tree(note, ()), equal_to(False))

    def test_a_job_with_no_steps_field_is_bad(self) -> None:
        """A job answer with no ``steps`` is not read as no failed step."""
        note = Note(check="c", text="[]", job="[{}]", repo=OWN, workflows=READ)
        with self.assertRaises(Bad):
            ended.before_tree(note, ())
