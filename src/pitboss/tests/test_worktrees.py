"""clean-worktrees lists, or removes, the worktrees whose work is finished and kept."""

import ast
import dataclasses
import json
import pathlib
import tempfile
import unittest
from typing import Protocol
from collections.abc import Mapping, Sequence

from hamcrest import assert_that, contains_string, equal_to, is_not

import pitboss
from pitboss import arguments, cli, worktrees

from .cliworld import run
from .doubles import fail


@dataclasses.dataclass
class Tree:
    """What git says of one worktree.

    Attributes:
        branch: its branch, none when it is detached.
        dirty: what ``status`` prints.
        unpushed: what ``rev-list`` prints.
        unreadable: whether ``status`` fails.
        stuck: whether ``worktree remove`` fails.
    """

    branch: str | None = "done"
    dirty: str = ""
    unpushed: str = ""
    unreadable: bool = False
    stuck: bool = False


class Seen(Protocol):
    """What a test reads back from the ``git`` it gave."""

    @property
    def removed(self) -> Sequence[str]:
        """The directories ``worktree remove`` was given."""

    @property
    def calls(self) -> Sequence[Sequence[str]]:
        """Every call."""


class Git:
    """A ``git`` that answers for each worktree by its path."""

    def __init__(self, trees: Mapping[str, Tree]) -> None:
        """Take the worktrees it knows.

        Args:
            trees: each by the name of its directory.
        """
        self.trees = trees
        self.calls: list[Sequence[str]] = []

    def tree_of(self, args: Sequence[str]) -> Tree:
        """Find the worktree a call is about.

        Args:
            args: the arguments of ``git``.

        Returns:
            Its facts.
        """
        return self.trees[pathlib.Path(args[-1] if args[0] != "-C" else args[1]).name]

    def __call__(self, args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of ``git``.

        Returns:
            What ``git`` prints.
        """
        self.calls.append(args)
        if args[0].startswith("--git-dir"):
            if self.tree_of(args).stuck:
                fail(1, "contains modified or untracked files")
            return ""
        tree = self.tree_of(args)
        verb = args[2]
        if verb == "symbolic-ref":
            return tree.branch + "\n" if tree.branch else fail(1, "")
        if verb == "rev-parse":
            return "/repo/.git\n"
        if tree.unreadable:
            fail(128, "not a git repository")
        return tree.dirty if verb == "status" else tree.unpushed

    @property
    def removed(self) -> Sequence[str]:
        """The directories ``worktree remove`` was asked for.

        Returns:
            Their names.
        """
        return [pathlib.Path(call[-1]).name for call in self.calls if "remove" in call]


def pulls(*heads: tuple[str, str | None]) -> str:
    """The answer of ``pulls?state=open``.

    Args:
        *heads: the branch and the repository it is in of each PR.

    Returns:
        The slurped answer.
    """
    rows = [
        {"number": n, "head": {"ref": ref, "repo": repo and {"full_name": repo}}}
        for n, (ref, repo) in enumerate(heads)
    ]
    return json.dumps([rows])


class Gh:
    """A ``gh`` that answers the open PRs."""

    def __init__(self, text: str) -> None:
        """Take the answer.

        Args:
            text: what it prints.
        """
        self.text = text

    def __call__(self, args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of ``gh``.

        Returns:
            The answer.
        """
        return self.text


class Directory(unittest.TestCase):
    """A directory of worktrees on disk, and the command run on it."""

    def setUp(self) -> None:
        """Make the directory."""
        holder = tempfile.TemporaryDirectory()
        self.addCleanup(holder.cleanup)
        self.root = pathlib.Path(holder.name)

    def worktree(self, names: str) -> None:
        """Make a linked worktree for each letter: a directory whose ``.git`` is a file.

        Args:
            names: one directory for each character.
        """
        for name in names:
            (self.root / name).mkdir()
            (self.root / name / ".git").write_text("gitdir: /repo/.git/worktrees/x\n")

    def clean(
        self, trees: Mapping[str, Tree], gh: str, *flags: str
    ) -> tuple[int, str, Seen]:
        """Run the command.

        Args:
            trees: what git says of each worktree.
            gh: the open PRs.
            *flags: more of the command line.

        Returns:
            The status, what it printed and the ``git`` it ran.
        """
        git = Git(trees)
        code, out = run(
            cli.main,
            "clean-worktrees",
            "o/r",
            str(self.root),
            *flags,
            call=Gh(gh),
            git=git,
        )
        return code, out, git


class Listing(Directory):
    """The dry run, and what keeps a worktree."""

    def test_a_finished_worktree_is_listed_and_not_removed(self) -> None:
        self.worktree("a")
        code, out, git = self.clean({"a": Tree()}, pulls())
        assert_that(out, equal_to(f"{self.root}/a: would remove\n"))
        assert_that((code, git.removed), equal_to((0, [])))

    def test_each_reason_keeps_a_worktree_and_is_said(self) -> None:
        self.worktree("bcdefg")
        (self.root / "plain").mkdir()
        (self.root / "clone" / ".git").mkdir(parents=True)
        (self.root / "file.txt").write_text("not a directory")
        trees = {
            "b": Tree(branch="busy"),
            "c": Tree(dirty=" M x"),
            "d": Tree(unpushed="abc"),
            "e": Tree(branch=None),
            "f": Tree(unreadable=True),
            "g": Tree(branch="busy"),
        }
        code, out, git = self.clean(trees, pulls(("busy", "o/r")), "--no-dry-run")
        said = dict(line.split(": ", 1) for line in out.splitlines())
        names = {pathlib.Path(k).name: v for k, v in said.items()}
        assert_that(
            names,
            equal_to(
                {
                    "b": "kept: its branch has an open PR",
                    "c": "kept: its tree is not clean",
                    "clone": "kept: not a linked worktree",
                    "d": "kept: it has commits no remote has",
                    "e": "kept: no branch is checked out",
                    "f": "kept: git could not read it",
                    "g": "kept: its branch has an open PR",
                    "plain": "kept: not a linked worktree",
                }
            ),
        )
        assert_that((code, git.removed), equal_to((0, [])))

    def test_a_pull_request_from_a_fork_or_a_deleted_one_keeps_nothing(self) -> None:
        self.worktree("a")
        self.worktree("b")
        trees = {"a": Tree(branch="x"), "b": Tree(branch="y")}
        heads = pulls(("x", "other/r"), ("y", None))
        _, out, _ = self.clean(trees, heads)
        assert_that(out, contains_string("a: would remove"))
        assert_that(out, contains_string("b: would remove"))

    def test_a_link_into_dev_is_kept(self) -> None:
        (self.root / "link").symlink_to("/dev/shm")
        code, out, git = self.clean({}, pulls(), "--no-dry-run")
        assert_that(out, contains_string("link: kept: under /dev"))
        assert_that((code, git.calls), equal_to((0, [])))
        assert_that(worktrees.in_dev(pathlib.Path("/dev")), equal_to(True))
        assert_that(worktrees.in_dev(self.root), equal_to(False))


class Removing(Directory):
    """The removal."""

    def test_only_finished_worktrees_are_removed(self) -> None:
        self.worktree("abc")
        trees = {"a": Tree(), "b": Tree(dirty="?? y"), "c": Tree()}
        code, out, git = self.clean(trees, pulls(), "--no-dry-run")
        assert_that(out, contains_string("a: removed"))
        assert_that(out, contains_string("b: kept: its tree is not clean"))
        assert_that((code, git.removed), equal_to((0, ["a", "c"])))
        assert_that(
            [call for call in git.calls if "remove" in call][0][:3],
            equal_to(["--git-dir=/repo/.git", "worktree", "remove"]),
        )

    def test_a_removal_git_refuses_is_said_and_fails_the_command(self) -> None:
        self.worktree("a")
        code, out, _ = self.clean({"a": Tree(stuck=True)}, pulls(), "--no-dry-run")
        assert_that(out, contains_string("a: failed: contains modified or untracked"))
        assert_that(code, equal_to(1))


class Unreadable(Directory):
    """What the command does when GitHub's answer is no list of PRs."""

    def test_it_removes_nothing(self) -> None:
        self.worktree("a")
        for answer in ("x", "[[1]]", '[[{"head": 1}]]', '[[{"head": {"ref": 1}}]]'):
            code, out, git = self.clean({"a": Tree()}, answer, "--no-dry-run")
            assert_that(out, contains_string("o/r: cannot read the open PRs"))
            assert_that((code, git.calls), equal_to((1, [])))


class Standing(unittest.TestCase):
    """The command stands alone."""

    def test_the_command_line_names_it(self) -> None:
        options = arguments.command_line(cli.REPO_COMMANDS).parse_args(
            ["clean-worktrees", "o/r", "d"]
        )
        assert_that(
            (options.repo, options.directory, options.no_dry_run),
            equal_to(("o/r", "d", False)),
        )
        assert_that(cli.COMMANDS, is_not(equal_to({})))
        assert_that("clean-worktrees" in cli.COMMANDS, equal_to(True))

    def test_it_reads_nothing_of_the_rest_of_pitboss(self) -> None:
        source = pathlib.Path(pitboss.__file__).with_name("worktrees.py").read_text()
        tree = ast.parse(source)
        taken = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.level == 1
            for alias in (node.names if node.module is None else [])
        } | {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.level == 1 and node.module
        }
        assert_that(taken, equal_to({"hub", "outcomes", "runner"}))
