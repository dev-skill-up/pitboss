"""Expansion: a block written here is the block the parser reads."""

import contextlib
import io
import pathlib
import re
import tempfile
import unittest
from collections.abc import Callable

from hamcrest import assert_that, contains_string, equal_to

from pitboss import ambients, cli, digests, expansion, hub

HEAD = "c" * 40
PLAN = "## Plan\n"
# A tag the pull request API rewrote inside a fence, up to what it changed.
TAG = re.compile(r"<(link |Source\.COMMENTS: 3>)")
# What it stored for each character it changed.
STORED = {0x1B: "^[", 0xA0: " "}


def said(output: str) -> Callable[[str], str]:
    """A shell that prints the same for every command.

    Args:
        output: what it prints.

    Returns:
        The shell.
    """
    return lambda command: output


def says_command(made: str, command: str) -> bool:
    """Say whether the parser reads a made block as the command alone.

    Args:
        made: the expansion.
        command: the command it was made for.

    Returns:
        Whether the Plan digests of the block and of the command are the same.
    """
    return digests.plan_digests(PLAN + made) == digests.plan_digests(
        f"{PLAN}$ {command}\n"
    )


def stored(body: str) -> str:
    """Store a body as the pull request API stored these (keyword: stored-as-is).

    U+00A0 is quire#1512's, ``<link `` is quire#1506's (its escaped form is as
    quire#1356 holds it), the enum's repr and U+001B are pitboss#707's.

    Args:
        body: the body written.

    Returns:
        The body read back.
    """
    tags = TAG.sub(lambda tag: f"`` &lt;{tag[1].replace('>', '&gt;')} ``", body)
    return tags.translate(STORED)


def made(command: str, output: str, head: str = HEAD) -> str:
    """Expand one command whose output is given.

    Args:
        command: the command.
        output: what it prints.
        head: the commit it runs at.

    Returns:
        The block.
    """
    return expansion.expand(f"$ {command}\n", said(output), head)


class TestExpand(unittest.TestCase):
    """Expand."""

    def test_the_opening_line_names_the_digest_and_head(self) -> None:
        """Both are in the form the parser reads."""
        want = (
            f"```pitboss-expand sha256={digests.text_digest('$ ls\na\n')} head={HEAD}"
        )
        assert_that(made("ls", "a\n").splitlines()[0], equal_to(want))

    def test_no_head_when_git_cannot_say(self) -> None:
        """An empty head is left out."""
        assert_that(made("ls", "a\n", "").count("head="), equal_to(0))

    def test_round_trip(self) -> None:
        """Whatever a command prints, the parser reads the block as the command."""
        cases = {
            "plain": ("ls", "a\nb\n"),
            "no newline": ("printf a", "a"),
            "no output": ("true", ""),
            "a fence in the output": ("cat x", "```\nbody\n```\n"),
        }
        for name, (command, output) in cases.items():
            with self.subTest(name):
                assert_that(
                    says_command(made(command, output), command), equal_to(True)
                )

    def test_a_stored_block_has_its_digest(self) -> None:
        """What the API changes in a body is not written as it is (pitboss#734)."""
        cases = {
            "U+00A0": "Chapter\xa01 \u00b7 page\xa01 of 1 in chapter\n",
            "a link": '      <link rel="icon" href="icon-...\n',
            "an enum": "comments not read for trust: (<Source.COMMENTS: 3>, 'x')\n",
            "a colour code": "\x1b[32m.\x1b[0m\n",
        }
        for name, output in cases.items():
            with self.subTest(name):
                body = stored(made("cat x", output))
                assert_that(says_command(body, "cat x"), equal_to(True))

    def test_the_marker_for_output_without_a_newline(self) -> None:
        """The block is closed by the marker, not by the end of the output."""
        assert_that(made("printf a", "a"), contains_string(expansion.NO_NEWLINE))

    def test_a_fence_longer_than_the_output_has(self) -> None:
        """The block opens with more backticks than any run in the output."""
        assert_that(
            made("cat x", "```\n").startswith("````pitboss-expand"), equal_to(True)
        )

    def test_other_lines_stay(self) -> None:
        """Only command lines are replaced."""
        text = expansion.expand("text\n$ ls\nafter\n", said("a\n"), HEAD)
        assert_that(text.startswith("text\n```"), equal_to(True))
        assert_that(text.endswith("```\nafter\n"), equal_to(True))

    def test_each_command_runs_once_as_written(self) -> None:
        """The shell is asked for each command, as written after the prompt."""
        asked: list[str] = []

        def shell(command: str) -> str:
            asked.append(command)
            return "x\n"

        expansion.expand("$ one\n$ two  \nplain\n", shell, HEAD)
        assert_that(asked, equal_to(["one", "two  "]))

    def test_an_edited_block_stays(self) -> None:
        """Text that was edited after it was made does not collapse."""
        edited = made("ls", "a\n").replace("a\n", "b\n", 1)
        assert_that(says_command(edited, "ls"), equal_to(False))


class TestExpandCommand(unittest.TestCase):
    """The command line."""

    def test_expand_prints_the_blocks(self) -> None:
        """``expand`` reads a file, runs it at the checkout's head and prints."""
        out = io.StringIO()
        with contextlib.ExitStack() as stack:
            where = stack.enter_context(tempfile.TemporaryDirectory())
            stack.enter_context(contextlib.redirect_stdout(out))
            path = pathlib.Path(where) / "t.md"
            path.write_text("$ echo hi\n")
            code = cli.main(
                ["expand", str(path)],
                git=lambda a: HEAD + "\n",
                ambient=ambients.Ambient(shell=said("hi\n")),
            )
        assert_that(code, equal_to(0))
        assert_that(
            out.getvalue(), contains_string(f" head={HEAD}\n$ echo hi\nhi\n```")
        )
        assert_that(says_command(out.getvalue(), "echo hi"), equal_to(True))

    def test_call_shell_gives_both_streams(self) -> None:
        """The real shell: standard output and error together, whatever the status."""
        assert_that(hub.call_shell("echo a; echo b >&2; exit 3"), equal_to("a\nb\n"))
