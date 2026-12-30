"""A block whose output holds an escape sequence written out (pitboss#746).

``data/dev-skill-up/pitboss/expand`` holds what the test of pitboss#745's Row 9
printed (its two lines of the difference, from a run at 052f1ead) and the body of
pitboss#746 twice, both read on 2026-12-26: ``stored`` as GitHub answers a plain
HTTP request, ``read`` as ``gh api`` 2.89.0 prints the same answer.
"""

import json
import unittest
from collections.abc import Sequence

from pitboss import digests, expansion

from .patterns import has, same
from .real import DATA
from .stored_bodies import stored

RECORDED = DATA / "dev-skill-up" / "pitboss" / "expand"
WRITTEN = "\\u001b[36;1m"
# What gh writes for the last five bits of a control character's code.
CARETS = "@ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_"
# The codes gh leaves as they are written: tab, line feed, vertical tab, return.
LEFT = (0x09, 0x0A, 0x0B, 0x0D)
# The line of src/pitboss/file_steps.py that row 5 of pitboss#777 shows.
LOOKBEHIND = """\
    return re.search(rf"(?<![\\w*-]){last}(?!\\w)", text) is not None
"""


def recorded(name: str) -> str:
    """Read the recorded body of pitboss#746.

    Args:
        name: ``stored`` or ``read``.

    Returns:
        The body.
    """
    answer: dict[str, str] = json.loads((RECORDED / f"746-{name}.json").read_text())
    return answer["body"]


def read_back(body: str) -> str:
    """Read a stored body as ``gh api`` prints it.

    Args:
        body: the body stored.

    Returns:
        The body, each written-out escape character in caret notation.
    """
    return body.replace("\\u001b", "\\^[")


def expanded(command: str, output: str) -> str:
    """Expand one command whose output is given.

    Args:
        command: the command.
        output: what it prints.

    Returns:
        The block.
    """
    return expansion.expand(f"$ {command}\n", lambda asked: output, "c" * 40)


def plan(rows: str) -> Sequence[str]:
    """Digest a Plan section.

    Args:
        rows: what is under its heading.

    Returns:
        Its digests.
    """
    return digests.plan_digests(f"## Plan\n{rows}")


class TestWrittenOutEscape(unittest.TestCase):
    """An escape sequence written out in what a command prints."""

    def test_a_block_is_stored_as_printed_and_its_digest_checks(self) -> None:
        """Row 9 of pitboss#745, as it is stored and as ``gh`` reads it."""
        printed = (RECORDED / "745-row-9.txt").read_text()
        has(printed, WRITTEN)
        block = expanded("ls", printed)
        has(block, f"\n$ ls\n{printed}```")
        for name, body in (("stored", block), ("read", read_back(block))):
            with self.subTest(name):
                same(plan(body), plan("$ ls\n"))

    def test_a_command_that_holds_one_is_run(self) -> None:
        """Its block is read as the command."""
        command = f"grep '{WRITTEN}' x"
        block = read_back(expanded(command, "a\n"))
        same(plan(block), plan(f"$ {command}\n"))

    def test_a_recorded_body_has_one_digest(self) -> None:
        """The digest is the stored text's, though ``gh`` prints another text."""
        stored, read = recorded("stored"), recorded("read")
        has(stored, WRITTEN)
        same(read_back(stored), read)
        same(digests.text_digest(read), digests.text_digest(stored))

    def test_each_code_gh_changes(self) -> None:
        """Every control character ``gh`` writes in caret notation is one text."""
        for code in (*range(0x20), *range(0x80, 0xA0)):
            caret = f"a \\^{CARETS[code % 32]} b"
            for form in (f"{code:04x}", f"{code:04X}"):
                with self.subTest(form):
                    same(
                        digests.text_digest(f"a \\u{form} b")
                        == digests.text_digest(caret),
                        code not in LEFT,
                    )

    def test_an_edited_block_stays(self) -> None:
        """A block changed after it was made is still found, escape or not."""
        block = read_back(expanded("ls", f"{WRITTEN}a\n"))
        for name, edited in (
            ("the text", block.replace("36;1ma", "36;1mb")),
            ("the escape", block.replace("\\^[", "\\^A")),
            ("the escape taken away", block.replace("\\^[", "")),
        ):
            with self.subTest(name):
                same(plan(edited) == plan("$ ls\n"), False)


class TestImageOpener(unittest.TestCase):
    """An exclamation mark before a bracket, which the API drops (pitboss#778)."""

    def test_a_negative_lookbehind_is_stored_as_written(self) -> None:
        """Row 5 of pitboss#777: its mark is coded and the digest checks."""
        body = stored(expanded("ls", LOOKBEHIND))
        has(body, LOOKBEHIND.replace("![", "\\u{21}["))
        same(plan(body), plan("$ ls\n"))
        same(body.replace("\\u{21}", "!").count(LOOKBEHIND), 1)
