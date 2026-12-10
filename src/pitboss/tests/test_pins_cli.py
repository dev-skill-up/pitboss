"""``lint pins <file>... | --discover``: statuses, git's list (keyword: lint-pins)."""

import contextlib
import io
import pathlib
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, equal_to, has_item, starts_with

from pitboss import cli, hub, pins_cli

from .pinstexts import EXACT, RANGED, SHA, steps
from .pinsasserts import assert_clean, assert_refused, assert_said, each
from .pinsworld import alone, lint, no_git, one, planted

CLEAN = steps(f"      - uses: actions/checkout@{SHA} # v4")
TAG = steps("      - uses: actions/checkout@v4")
CANNOT = "error: pitboss lint pins: cannot read "


def git_in(root: pathlib.Path) -> hub.Runner:
    """Run the real git in a directory.

    Args:
        root: the directory.

    Returns:
        The runner.
    """
    return lambda args: hub.call_git(["-C", str(root), *args])


def listing(*names: str) -> hub.Runner:
    """Answer ``git ls-files`` with a list, after checking it was asked so.

    Args:
        *names: the files listed.

    Returns:
        The runner.
    """

    def answer(args: Sequence[str]) -> str:
        assert_that(tuple(args), equal_to(pins_cli.LISTING))
        return "".join(name + "\0" for name in names)

    return answer


def not_run(args: Sequence[str]) -> str:
    """Fail as a git that cannot be started.

    Args:
        args: unused.

    Returns:
        Never: it always raises.

    Raises:
        FileNotFoundError: always.
    """
    raise FileNotFoundError("git")


class TestStatus(unittest.TestCase):
    """0 clean, 1 refused, 2 for the usage or a file that cannot be read."""

    def test_the_status_of_several_files_is_the_worst(self) -> None:
        """The status of several files is the worst."""
        with planted({"tag.yml": TAG, "clean.yml": CLEAN}) as root:
            assert_that(lint(root, ["tag.yml", "clean.yml"]).status, equal_to(1))
            assert_clean(lint(root, ["clean.yml", "clean.yml"]))
            unread = lint(root, ["absent.yml", "tag.yml"])
        assert_that(unread.status, equal_to(2))
        assert_that(unread.err, has_item(CANNOT + "absent.yml"))
        assert_that(unread.err[1], starts_with("tag.yml:4: uses 'actions/checkout@v4'"))

    def test_no_file_is_the_usage(self) -> None:
        """No file is the usage."""
        usage = ["usage: pitboss lint pins <file>... | --discover"]
        assert_said(alone([]), 2, usage)

    def test_discover_beside_a_file_or_twice_is_a_file_name(self) -> None:
        """Discover beside a file or twice is a file name."""
        for names in (["--discover", "clean.yml"], ["--discover", "--discover"]):
            with self.subTest(names):
                with planted({"clean.yml": CLEAN}) as root:
                    linted = lint(root, names)
                assert_that(linted.status, equal_to(2))
                assert_that(linted.err, has_item(CANNOT + "--discover"))

    def test_the_last_line_without_a_newline_is_read(self) -> None:
        """The last line without a newline is read."""
        lines = "".join(f"      - run: echo {i}\n" for i in range(1, 20001))
        with planted({}) as root:
            (root / "long.yml").write_text(lines + "      - uses: a/b@v1")
            linted = lint(root, ["long.yml"])
        assert_refused(linted, "not pinned", "long.yml:20001")


class TestCommandLine(unittest.TestCase):
    """The command reads its files from the current directory."""

    def test_lint_pins_runs_from_the_command_line(self) -> None:
        """Lint pins runs from the command line."""
        err = io.StringIO()
        with planted({"w.yml": TAG}) as root, contextlib.redirect_stderr(err):
            name = str(root / "w.yml")
            status = cli.main(["lint", "pins", name], git=listing())
        assert_that(status, equal_to(1))
        assert_that(err.getvalue(), equal_to(one(TAG, name).err[0] + "\n"))

    def test_discover_alone_asks_git(self) -> None:
        """Discover alone asks git."""
        with planted({"w.yml": CLEAN}) as root:
            git = listing(str(root / "w.yml"))
            assert_that(cli.main(["lint", "pins", "--discover"], git=git), equal_to(0))


# A repository: one file tracked, the others untracked, some ignored.
REPOSITORY = {
    ".github/workflows/check.yml": CLEAN,
    ".github/workflows/planted.yml": TAG,
    ".github/workflows/ignored.yml": TAG,
    ".github/actions/x/action.yaml": TAG,
    "sub/package.json": RANGED,
    "ats2.bats": "",
    "build/ignored.yml": TAG,
    "tests/fx/check-pins-fixture": "a range is the point of the fixture",
    "tests/fx/package.json": RANGED,
    "other/notes.yml": TAG,
    ".gitignore": "build/\n.github/workflows/ignored.yml",
}


class TestDiscover(unittest.TestCase):
    """``--discover`` checks what git lists: tracked, or untracked and not ignored."""

    def test_the_files_git_lists_are_checked_as_named(self) -> None:
        """The files git lists are checked as named."""
        with planted(REPOSITORY) as root:
            git = git_in(root)
            git(["init", "-q", "."])
            git(["add", ".github/workflows/check.yml"])
            linted = lint(root, ["--discover"], git)
        refused = sorted(line.split(":")[0] for line in linted.err)
        expected = [".github/actions/x/action.yaml", ".github/workflows/planted.yml"]
        expected += ["ats2.bats", "ats2.bats", "sub/package.json", "sub/package.json"]
        assert_that((linted.status, refused), equal_to((1, expected)))
        fixture = (
            "tests/fx/package.json:1: unpinned: a range is the point of the fixture"
        )
        assert_that(linted.out, equal_to([fixture]))

    def test_a_workspace_is_walked_from_the_root(self) -> None:
        """A workspace is walked from the root."""
        files = {
            "pnpm-workspace.yaml": "",
            "pnpm-lock.yaml": "",
            "packages/a/package.json": EXACT,
            "packages/a/example/package.json": EXACT,
        }
        with planted(files) as root:
            names = ("packages/a/package.json", "packages/a/example/package.json")
            assert_clean(lint(root, ["--discover"], listing(*names)))

    def test_nothing_to_check_is_2(self) -> None:
        """Nothing to check is 2."""
        assert_said(alone(["--discover"], listing()), 2, [pins_cli.NOTHING])

    def test_a_git_that_fails_or_cannot_run_is_2(self) -> None:
        """A git that fails or cannot run is 2."""
        failing = {"failed": no_git, "not run": not_run}
        gits = {name: alone(["--discover"], git) for name, git in failing.items()}
        each(self, gits, lambda linted: assert_said(linted, 2, [pins_cli.GIT_FAILED]))
