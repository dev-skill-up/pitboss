"""clean-worktrees lists, or removes, the worktrees whose work is finished and kept."""

import ast
import dataclasses
import json
import pathlib
import tempfile
import unittest
from collections.abc import Callable, Mapping, Sequence
from typing import Protocol

from hamcrest import assert_that, contains_string, equal_to

import pitboss
from pitboss import arguments, cli, worktrees

from .cliworld import run
from .doubles import fail


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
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
        """The directories ``worktree remove`` was given.

        Returns:
            Their names.
        """

    @property
    def calls(self) -> Sequence[Sequence[str]]:
        """Every call.

        Returns:
            The arguments of each.
        """


def tree_of(trees: Mapping[str, Tree], args: Sequence[str]) -> Tree:
    """Find the worktree a call is about.

    Args:
        trees: each by the name of its directory.
        args: the arguments of ``git``.

    Returns:
        Its facts.
    """
    return trees[pathlib.Path(args[1] if args[0] == "-C" else args[-1]).name]


def read_branch(tree: Tree) -> str:
    """Answer ``symbolic-ref``.

    Args:
        tree: the worktree.

    Returns:
        Its branch.
    """
    return tree.branch + "\n" if tree.branch else fail(1, "")


def read_common(tree: Tree) -> str:
    """Answer ``rev-parse``.

    Args:
        tree: the worktree.

    Returns:
        The repository's own directory.
    """
    return "/repo/.git\n"


def read_dirty(tree: Tree) -> str:
    """Answer ``status``.

    Args:
        tree: the worktree.

    Returns:
        What is changed in it.
    """
    return fail(128, "not a git repository") if tree.unreadable else tree.dirty


def read_unpushed(tree: Tree) -> str:
    """Answer ``rev-list``.

    Args:
        tree: the worktree.

    Returns:
        The commits no remote has.
    """
    return tree.unpushed


ANSWERS: Mapping[str, Callable[[Tree], str]] = {
    "symbolic-ref": read_branch,
    "rev-parse": read_common,
    "status": read_dirty,
    "rev-list": read_unpushed,
}


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Git:
    """A ``git`` that answers for each worktree by its path.

    Attributes:
        trees: what it says of each, by the name of its directory.
    """

    trees: Mapping[str, Tree]
    _log: list[Sequence[str]] = dataclasses.field(default_factory=list)

    def __call__(self, args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of ``git``.

        Returns:
            What ``git`` prints.
        """
        self._log.append(args)
        tree = tree_of(self.trees, args)
        if args[0].startswith("--git-dir"):
            return fail(1, "contains modified or untracked files") if tree.stuck else ""
        return ANSWERS[args[2]](tree)

    @property
    def calls(self) -> Sequence[Sequence[str]]:
        """Every call.

        Returns:
            The arguments of each.
        """
        return self._log

    @property
    def removed(self) -> Sequence[str]:
        """The directories ``worktree remove`` was asked for.

        Returns:
            Their names.
        """
        return [pathlib.Path(call[-1]).name for call in self._log if "remove" in call]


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


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Gh:
    """A ``gh`` that answers the open PRs.

    Attributes:
        text: what it prints.
    """

    text: str

    def __call__(self, args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of ``gh``.

        Returns:
            The answer, whatever was asked.
        """
        return self.text


def scratch(case: unittest.TestCase) -> pathlib.Path:
    """Make a directory that goes when the test ends.

    Args:
        case: the test.

    Returns:
        The directory.
    """
    holder = tempfile.TemporaryDirectory()
    case.addCleanup(holder.cleanup)
    return pathlib.Path(holder.name)


def worktrees_in(root: pathlib.Path, letters: str) -> None:
    """Make a linked worktree for each letter: a directory whose ``.git`` is a file.

    Args:
        root: where they are made.
        letters: one directory for each character.
    """
    for directory in letters:
        (root / directory).mkdir()
        (root / directory / ".git").write_text("gitdir: /repo/.git/worktrees/x\n")


def clean(
    root: pathlib.Path, trees: Mapping[str, Tree], gh: str, *flags: str
) -> tuple[int, str, Seen]:
    """Run the command.

    Args:
        root: the directory of worktrees.
        trees: what git says of each worktree.
        gh: the open PRs.
        *flags: more of the command line.

    Returns:
        The status, what it printed and the ``git`` it ran.
    """
    git = Git(trees=trees)
    code, out = run(
        cli.main, "clean-worktrees", "o/r", str(root), *flags, call=Gh(text=gh), git=git
    )
    return code, out, git


KEPT = {
    "b": (Tree(branch="busy"), "its branch has an open PR"),
    "c": (Tree(dirty=" M x"), "its tree is not clean"),
    "d": (Tree(unpushed="abc"), "it has commits no remote has"),
    "e": (Tree(branch=None), "no branch is checked out"),
    "f": (Tree(unreadable=True), "git could not read it"),
}


class Listing(unittest.TestCase):
    """The dry run, and what keeps a worktree."""

    def test_a_finished_worktree_is_listed_and_not_removed(self) -> None:
        """The default lists and removes nothing."""
        root = scratch(self)
        worktrees_in(root, "a")
        code, out, git = clean(root, {"a": Tree()}, pulls())
        assert_that(out, equal_to(f"{root}/a: would remove\n"))
        assert_that((code, git.removed), equal_to((0, [])))

    def test_each_reason_keeps_a_worktree_and_is_said(self) -> None:
        """A worktree with an open PR, changes, unpushed commits and the like stays."""
        root = scratch(self)
        worktrees_in(root, "".join(KEPT))
        trees = {name: tree for name, (tree, _) in KEPT.items()}
        code, out, git = clean(root, trees, pulls(("busy", "o/r")), "--no-dry-run")
        for name, (_, reason) in KEPT.items():
            assert_that(out, contains_string(f"/{name}: kept: {reason}\n"))
        assert_that((code, git.removed), equal_to((0, [])))

    def test_what_is_not_a_worktree_is_kept(self) -> None:
        """A plain directory and a clone stay, and a file is not listed."""
        root = scratch(self)
        (root / "plain").mkdir()
        (root / "clone" / ".git").mkdir(parents=True)
        (root / "file.txt").write_text("not a directory")
        code, out, git = clean(root, {}, pulls(), "--no-dry-run")
        assert_that(out, contains_string("/plain: kept: not a linked worktree\n"))
        assert_that(out, contains_string("/clone: kept: not a linked worktree\n"))
        assert_that("file.txt" in out, equal_to(False))
        assert_that((code, git.calls), equal_to((0, [])))

    def test_a_pull_request_from_a_fork_or_a_deleted_one_keeps_nothing(self) -> None:
        """Only a PR from the repository's own branch keeps a worktree."""
        root = scratch(self)
        worktrees_in(root, "ab")
        trees = {"a": Tree(branch="x"), "b": Tree(branch="y")}
        heads = pulls(("x", "other/r"), ("y", None))
        _, out, _ = clean(root, trees, heads)
        assert_that(out, contains_string("a: would remove"))
        assert_that(out, contains_string("b: would remove"))

    def test_a_link_into_dev_is_kept(self) -> None:
        """A link to a path under /dev is kept without a git call."""
        root = scratch(self)
        (root / "link").symlink_to("/dev/shm")
        _, out, git = clean(root, {}, pulls(), "--no-dry-run")
        assert_that(out, contains_string("link: kept: under /dev"))
        assert_that(git.calls, equal_to([]))

    def test_only_a_path_under_dev_is_in_dev(self) -> None:
        """/dev and what lies in it are in /dev; a scratch directory is not."""
        for inside in ("/dev", "/dev/shm/x"):
            assert_that(worktrees.in_dev(pathlib.Path(inside)), equal_to(True))
        assert_that(worktrees.in_dev(scratch(self)), equal_to(False))


class Removing(unittest.TestCase):
    """The removal."""

    def test_only_finished_worktrees_are_removed(self) -> None:
        """A finished worktree goes, through its repository, and a dirty one stays."""
        root = scratch(self)
        worktrees_in(root, "abc")
        trees = {"a": Tree(), "b": Tree(dirty="?? y"), "c": Tree()}
        code, out, git = clean(root, trees, pulls(), "--no-dry-run")
        assert_that(out, contains_string("a: removed"))
        assert_that(out, contains_string("b: kept: its tree is not clean"))
        assert_that((code, git.removed), equal_to((0, ["a", "c"])))
        assert_that(
            [call for call in git.calls if "remove" in call][0][:3],
            equal_to(["--git-dir=/repo/.git", "worktree", "remove"]),
        )

    def test_a_removal_git_refuses_is_said_and_fails_the_command(self) -> None:
        """A removal that fails is said with git's words and the status is 1."""
        root = scratch(self)
        worktrees_in(root, "a")
        code, out, _ = clean(root, {"a": Tree(stuck=True)}, pulls(), "--no-dry-run")
        assert_that(out, contains_string("a: failed: contains modified or untracked"))
        assert_that(code, equal_to(1))


class Unreadable(unittest.TestCase):
    """What the command does when GitHub's answer is no list of PRs."""

    def test_it_removes_nothing(self) -> None:
        """No git call is made and the status is 1."""
        root = scratch(self)
        worktrees_in(root, "a")
        for answer in ("x", "[[1]]", '[[{"head": 1}]]', '[[{"head": {"ref": 1}}]]'):
            code, out, git = clean(root, {"a": Tree()}, answer, "--no-dry-run")
            assert_that(out, contains_string("o/r: cannot read the open PRs"))
            assert_that((code, git.calls), equal_to((1, [])))


class Standing(unittest.TestCase):
    """The command stands alone."""

    def test_the_command_line_names_it(self) -> None:
        """The parser takes the repository, the directory and the flag."""
        options = arguments.command_line(cli.REPO_COMMANDS).parse_args(
            ["clean-worktrees", "o/r", "d"]
        )
        assert_that(
            (options.repo, options.directory, options.no_dry_run),
            equal_to(("o/r", "d", False)),
        )
        assert_that("clean-worktrees" in cli.COMMANDS, equal_to(True))

    def test_it_reads_nothing_of_the_rest_of_pitboss(self) -> None:
        """The module imports only the edge: hub, outcomes and runner."""
        source = pathlib.Path(pitboss.__file__).with_name("worktrees.py").read_text()
        taken = {
            alias.name
            for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.ImportFrom) and node.level == 1 and not node.module
            for alias in node.names
        }
        assert_that(taken, equal_to({"hub", "outcomes", "runner"}))
