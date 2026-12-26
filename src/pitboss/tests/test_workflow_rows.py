"""The values of a workflow file as YAML writes them (keyword: before-tree)."""

import unittest
from collections.abc import Sequence

from hamcrest import assert_that, equal_to

from . import noted

# A value of ``name:`` and the text it is, each as PyYAML reads it.
QUOTED = {
    '"Fix #3"': "Fix #3",
    '"Fix #3"  # why': "Fix #3",
    "'it''s'": "it's",
    r'"a \"b\" \\ \x41\u00e9\/"': 'a "b" \\ A\u00e9/',
}
VALUES = {
    "a#b  # why": "a#b",
    "make &all || exit": "make &all || exit",
    "say \"a\" 'b'": "say \"a\" 'b'",
    "&anchor !!str text": "text",
    ">": "Run x",
    ">\n  one\n  two\n\n  three": "one two\nthree",
    ">-\n  one\n    deep\n  two": "one\n  deep\ntwo",
    "|2-\n   one": " one",
    '"one\n  two\n\n  three\\\n  four"': "one two\nthreefour",
    "'one\n\n  two'": "one\ntwo",
    "one\n  two\n  # why": "one two",
    "\n  # why\n  under": "under",
    "": "Run x",
}
# Values this reads as unread: the name GitHub shows is not known.
UNREAD = ("*alias", '"not closed', "[a,\n  b\n]", "{a: b}", "'a' b")
# A step whose values hold lines that look like a workflow's.
HOLDING = {
    "an item that is a block": "- name: A\n  uses: x/y@v1\n  with:\n    args:\n"
    "    - |\n      steps:\n      - run: p",
    "a script in double quotes": '- name: A\n  run: "a\n\n    steps:\n    - run: p"',
    "a script in single quotes": "- name: A\n  run: 'a\n\n    steps:\n    - run: p'",
    "an input named steps": "- name: A\n  uses: x/y@v1\n  with:\n    steps:\n"
    "    - run: p",
    "keys in quotes": "- \"name\": A\n  'uses': x/y@v1",
}


def shown(items: str) -> Sequence[Sequence[str]]:
    """Read the jobs of a file of one job.

    Args:
        items: the items under its ``steps:``.

    Returns:
        The names of the steps of each job.
    """
    return [[step.shown for step in job] for job in noted.jobs_in(items)]


def item(said: str) -> str:
    """Write a step whose name is after its script.

    Args:
        said: the value of its ``name:``.

    Returns:
        The step.
    """
    return "- run: x\n  name: " + said.replace("\n", "\n  ")


class TestValues(unittest.TestCase):
    """Each way YAML writes a value."""

    def test_a_quoted_value_is_the_text_in_its_quotes(self) -> None:
        """A quote in it, an escape, a ``#`` that is no comment."""
        for said, wanted in QUOTED.items():
            with self.subTest(said):
                assert_that(shown(item(said)), equal_to([[wanted]]))

    def test_a_value_is_what_yaml_says(self) -> None:
        """Comments, blocks and values of several lines."""
        for said, wanted in VALUES.items():
            with self.subTest(said):
                assert_that(
                    shown(f"{item(said)}\n- run: y"), equal_to([[wanted, "Run y"]])
                )

    def test_a_value_not_read_has_no_text(self) -> None:
        """An alias, a value in brackets, one that is not YAML: not the script's."""
        for said in UNREAD:
            with self.subTest(said):
                assert_that(shown(item(said)), equal_to([[""]]))

    def test_a_folded_script_is_shown_by_its_first_line(self) -> None:
        """``run: >`` joins its lines; ``run: |`` does not."""
        for mark, wanted in ((">", "Run a b"), ("|", "Run a")):
            with self.subTest(mark):
                assert_that(shown(f"- run: {mark}\n    a\n    b"), equal_to([[wanted]]))

    def test_the_text_of_a_value_is_no_job(self) -> None:
        """What looks like a job's steps in a value, or in an input, is none."""
        for why, items in HOLDING.items():
            with self.subTest(why):
                assert_that(shown(items), equal_to([["A"]]))
