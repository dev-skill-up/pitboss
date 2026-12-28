"""Expansion: a block written here is the block the parser reads."""

import contextlib
import io
import pathlib
import re
import tempfile
import unittest
from collections.abc import Callable, MutableSequence

from hamcrest import assert_that, contains_string, equal_to

from pitboss import ambients, cli, digests, expansion, hub

HEAD = "c" * 40
PLAN = "## Plan\n"
# What the pull request API stored for what it matches, inside a fence.
REWRITTEN = (
    (re.compile("<link"), "`` &lt;link ``"),
    (re.compile("<Source\\.COMMENTS: 3>"), "`` &lt;Source.COMMENTS: 3&gt; ``"),
    (re.compile("^r(?=echeck\\b)", re.MULTILINE), "\u00b7r\u00b7"),
    (re.compile("@d(ependabot r)(?=ebase|ecreate)"), "\u00b7@\u00b7d\u00b7\\1\u00b7"),
    (re.compile("https?://\\S{124,}"), "`` \\g<0> ``"),
    (re.compile("(?<=\\(\\?)!"), ""),
)
# An address of 124 characters until its tags are written by their code.
GROWN = f"https://a.b/{'c' * 100}/<img/<img/x\n"
# What it stored for each character it changed.
STORED = {0x1B: "^[", 0xA0: " ", 0xFEFF: None}


def said(output: str) -> Callable[[str], str]:
    """A shell that prints the same for every command.

    Args:
        output: what it prints.

    Returns:
        The shell.
    """
    return lambda command: output


def keeping(asked: MutableSequence[str]) -> Callable[[str], str]:
    """A shell that keeps each command it is asked for.

    Args:
        asked: where it keeps them.

    Returns:
        The shell.
    """

    def shell(command: str) -> str:
        asked.append(command)
        return "x\n"

    return shell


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

    U+00A0 is quire#1512's and ``<link`` quire#1506's (its escaped form as
    quire#1356 holds it), the enum's repr and U+001B pitboss#707's, ``recheck`` and
    the long run from an address quire#1429's, U+FEFF bats#792's, the command to
    Dependabot quire#1381's and the negative lookahead pitboss#756's (it lost its
    exclamation mark; the other groups of a pattern stayed).

    Args:
        body: the body written.

    Returns:
        The body read back.
    """
    for changed, form in REWRITTEN:
        body = changed.sub(form, body)
    return body.translate(STORED)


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

    def test_a_heading_in_a_block_ends_no_plan(self) -> None:
        """The rows after an output's line that starts ``## `` count (pitboss#738)."""
        want = digests.plan_digests(f"{PLAN}$ cat x\n$ ls\n")
        for line in ("x Plan", "## Plan", "## Execution"):
            with self.subTest(line):
                rows = made("cat x", f"{line}\n") + made("ls", "a\n")
                body = f"{PLAN}{rows}## Execution\ndone\n"
                assert_that(digests.plan_digests(body), equal_to(want))

    def test_a_stored_block_has_its_digest(self) -> None:
        """What the API changes in a body is not written as it is (pitboss#734)."""
        cases = {
            "U+00A0": "Chapter\xa01 \u00b7 page\xa01 of 1 in chapter\n",
            "a link": '      <link rel="icon" href="icon-...\n',
            "an enum": "comments not read for trust: (<Source.COMMENTS: 3>, 'x')\n",
            "a colour code": "\x1b[32m.\x1b[0m\n",
            "a mark of order": "build\t\ufeff2026-12-12T03:17:41Z shell\n",
            "recheck": "text-lint / lint queued\nrecheck queued\n",
            "a command to a bot": "`@dependabot rebase` or `@dependabot recreate`\n",
            "a long address": f'{{"url":"https://api.github.com/{"a" * 240}"}}\n',
            "an address with a tag": GROWN,
            "a negative lookahead": '+    r";(?![^()]*\\))|(?=x)|(?:y)"\n',
            "one address in another": f'http://a.b/"{"https://c.d/" * 30}\n',
        }
        for name, output in cases.items():
            with self.subTest(name):
                body = stored(made("cat x", output))
                assert_that(says_command(body, "cat x"), equal_to(True))

    def test_a_stored_text_is_not_written_again(self) -> None:
        """A text written for the API holds nothing the API changes."""
        once = expansion.storable(GROWN)
        assert_that(expansion.storable(once), equal_to(once))

    def test_a_changed_character_is_written_by_its_code(self) -> None:
        """The block names what it did; an output with none is written as it is."""
        assert_that(
            made("cat x", "a\xa0b <LINK c <div> \u200b\n(?!b)(?=c)(?:d)\n"),
            contains_string(
                "\na\\u{a0}b \\u{3c}LINK c <div> \\u{200b}\n"
                "(?\\u{21}b)(?=c)(?:d)\n" + expansion.CODED + "```"
            ),
        )
        plain = f"\ta <linked> \u00b7 \u203a a recheck\nhttps://a.b/{'c' * 100}\n"
        assert_that(made("cat x", plain), contains_string(f"\n{plain}```"))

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

    def test_only_a_line_feed_starts_a_line(self) -> None:
        """A prompt after another line break is text: it is neither read nor run."""
        for apart in "\x0b\x0c\x1c\x85\u2028":
            with self.subTest(repr(apart)):
                asked: list[str] = []
                text = f"note{apart}$ grep '<link' x\n"
                assert_that(
                    [expansion.expand(text, keeping(asked), HEAD), asked],
                    equal_to([text, []]),
                )

    def test_each_command_runs_once_as_written(self) -> None:
        """The shell is asked for each command, as written after the prompt."""
        asked: list[str] = []
        expansion.expand("$ one\n$ two  \nplain\n", keeping(asked), HEAD)
        assert_that(asked, equal_to(["one", "two  "]))

    def test_an_edited_block_stays(self) -> None:
        """Text that was edited after it was made does not collapse."""
        edited = made("ls", "a\n").replace("a\n", "b\n", 1)
        assert_that(says_command(edited, "ls"), equal_to(False))


def run(template: str, shell: Callable[[str], str]) -> tuple[int, str]:
    """Run ``expand`` on a template.

    Args:
        template: the text.
        shell: runs its commands.

    Returns:
        The exit status and what it printed on either stream.
    """
    out = io.StringIO()
    with contextlib.ExitStack() as stack:
        where = stack.enter_context(tempfile.TemporaryDirectory())
        stack.enter_context(contextlib.redirect_stdout(out))
        stack.enter_context(contextlib.redirect_stderr(out))
        path = pathlib.Path(where) / "t.md"
        path.write_text(template)
        code = cli.main(
            ["expand", str(path)],
            git=lambda a: HEAD + "\n",
            ambient=ambients.Ambient(shell=shell),
        )
    return code, out.getvalue()


class TestExpandCommand(unittest.TestCase):
    """The command line."""

    def test_expand_prints_the_blocks(self) -> None:
        """``expand`` reads a file, runs it at the checkout's head and prints."""
        code, out = run("$ echo hi\n", said("hi\n"))
        assert_that(code, equal_to(0))
        assert_that(out, contains_string(f" head={HEAD}\n$ echo hi\nhi\n```"))
        assert_that(says_command(out, "echo hi"), equal_to(True))

    def test_a_command_the_api_changes_is_refused(self) -> None:
        """Its reason is said, and no command of the template ran."""
        asked: list[str] = []
        code, out = run("$ ls\n$ grep '<link ' x\n", keeping(asked))
        assert_that([code, asked], equal_to([1, []]))
        said_why = (
            "expand: refused: a command holds what the pull request API changes, a"
            " character of it written here by its code: grep '\\u{3c}link ' x (a"
            " redirect is kept with a space after its <)\n"
        )
        assert_that(out, equal_to(said_why))

    def test_a_command_with_a_negative_lookahead_is_refused(self) -> None:
        """It is refused with the others, and not run (pitboss#757)."""
        asked: list[str] = []
        code, out = run("$ grep -P 'a(?!b)' x\n", keeping(asked))
        assert_that([code, asked], equal_to([1, []]))
        assert_that(out, contains_string("by its code: grep -P 'a(?\\u{21}b)' x ("))

    def test_call_shell_gives_both_streams(self) -> None:
        """The real shell: standard output and error together, whatever the status."""
        assert_that(hub.call_shell("echo a; echo b >&2; exit 3"), equal_to("a\nb\n"))
