"""clean-worktrees lists, or removes, the worktrees whose work is finished and kept."""

import ast
import contextlib
import dataclasses
import functools
import io
import json
import pathlib
import subprocess
import tempfile
import unittest
from collections.abc import Callable, Mapping, Sequence

from hamcrest import assert_that, contains_string, equal_to

import pitboss
from pitboss import arguments, cli, hub, worktrees

from .cliworld import run
from .doubles import fail


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Tree:
    """What git says of one worktree.

    Attributes:
        branch: its branch, empty when it is detached.
        tracked: what ``for-each-ref`` prints of the branch it tracks.
        pushed: what ``for-each-ref`` prints of the remote branch of its name.
        url: the address of the remote.
        dirty: what ``status`` prints.
        unpushed: what ``rev-list`` prints.
        unreadable: whether ``status`` fails.
        stuck: whether ``worktree remove`` fails.
    """

    branch: str = "done"
    tracked: str = "origin refs/heads/done"
    pushed: str = ""
    url: str = "https://github.com/o/r.git"
    dirty: str = ""
    unpushed: str = ""
    unreadable: bool = False
    stuck: bool = False


def tree_of(trees: Mapping[str, Tree], args: Sequence[str]) -> Tree:
    """Find the worktree a call is about.

    Args:
        trees: each by the name of its directory.
        args: the arguments of ``git``.

    Returns:
        Its facts.
    """
    return trees[pathlib.Path(args[1] if args[0] == "-C" else args[-1]).name]


# What git prints for each command a worktree is asked.
ANSWERS: Mapping[str, Callable[[Tree], str]] = {
    "branch": lambda tree: tree.branch + "\n",
    "tracked": lambda tree: tree.tracked + "\n",
    "for-each-ref": lambda tree: tree.pushed,
    "config": lambda tree: tree.url + "\n",
    "rev-parse": lambda tree: "/repo/.git\n",
    "status": lambda tree: (
        fail(128, "not a git repository") if tree.unreadable else tree.dirty
    ),
    "rev-list": lambda tree: tree.unpushed,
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
        return ANSWERS["tracked" if args[3].startswith("--format=") else args[2]](tree)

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
        {"number": number, "head": {"ref": ref, "repo": repo and {"full_name": repo}}}
        for number, (ref, repo) in enumerate(heads)
    ]
    return json.dumps([rows])


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Gh:
    """A ``gh`` that answers the open PRs, and ``main`` as the default branch.

    Attributes:
        text: what it prints of the open PRs.
    """

    text: str

    def __call__(self, args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of ``gh``.

        Returns:
            The open PRs, or the repository.
        """
        return self.text if "pulls" in args[-1] else '[{"default_branch": "main"}]'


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
) -> tuple[int, str, "Git"]:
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
    "b": (Tree(tracked="origin refs/heads/busy"), "its branch has an open PR"),
    "c": (Tree(dirty=" M x"), "its tree is not clean"),
    "d": (Tree(unpushed="abc"), "its branch has commits no remote has"),
    "f": (Tree(unreadable=True), "git could not read it"),
    "g": (Tree(tracked=" "), "its branch tracks no remote branch"),
    "h": (
        Tree(url="git@github.com:other/r.git"),
        "its branch tracks another repository",
    ),
    "i": (
        Tree(url="https://gitlab.com/o/r.git"),
        "its branch tracks another repository",
    ),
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
        trees = {
            "a": Tree(tracked="origin refs/heads/x"),
            "b": Tree(tracked="origin refs/heads/y"),
        }
        heads = pulls(("x", "other/r"), ("y", None))
        _, out, _ = clean(root, trees, heads)
        assert_that(out, contains_string("a: would remove"))
        assert_that(out, contains_string("b: would remove"))

    def test_a_link_is_kept_and_a_worktree_asked_exactly(self) -> None:
        """A link is not judged; untracked files count whatever the user's setting."""
        root = scratch(self)
        worktrees_in(root, "a")
        (root / "link").symlink_to(root / "a")
        trees = {"a": Tree(url="ssh://git@github.com/O/R")}
        _, out, git = clean(root, trees, pulls())
        assert_that(out, contains_string("/a: would remove\n"))
        assert_that(out, contains_string(f"{root}/link: kept: a symbolic link\n"))
        asked = [
            ["branch", "--show-current"],
            ["for-each-ref", worktrees.TRACKED, "refs/heads/done"],
            ["config", "--get", "remote.origin.url"],
            ["status", "--porcelain", "--untracked-files=normal"],
            ["rev-list", "HEAD", "--not", "--remotes"],
        ]
        assert_that(git.calls, equal_to([["-C", f"{root}/a", *a] for a in asked]))

    def test_the_local_name_alone_has_the_open_pr(self) -> None:
        """A branch made from main and pushed without -u is kept by its own PR."""
        root = scratch(self)
        worktrees_in(root, "a")
        tree = Tree(branch="worker/7", tracked="origin refs/heads/main", pushed="x")
        _, out, _ = clean(root, {"a": tree}, pulls(("worker/7", "o/r")))
        assert_that(out, equal_to(f"{root}/a: kept: its branch has an open PR\n"))

    def test_a_branch_never_pushed_under_its_name_is_kept(self) -> None:
        """A branch made from main is kept until a remote branch has its name."""
        root = scratch(self)
        worktrees_in(root, "ab")
        started = Tree(branch="worker/7", tracked="origin refs/heads/main")
        trees = {"a": started, "b": dataclasses.replace(started, pushed="x")}
        _, out, git = clean(root, trees, pulls())
        assert_that(
            out,
            equal_to(
                f"{root}/a: kept: its branch was never pushed under its name\n"
                f"{root}/b: would remove\n"
            ),
        )
        asked = ["-C", f"{root}/a", "for-each-ref", "refs/remotes/origin/worker/7"]
        assert_that(asked in git.calls, equal_to(True))

    def test_the_tracked_branch_is_matched_not_the_local_name(self) -> None:
        """A local branch named otherwise is kept by the open PR of what it tracks."""
        root = scratch(self)
        worktrees_in(root, "a")
        tree = Tree(branch="fix", tracked="up refs/heads/worker/1")
        _, out, git = clean(root, {"a": tree}, pulls(("worker/1", "o/r")))
        assert_that(out, equal_to(f"{root}/a: kept: its branch has an open PR\n"))
        assert_that(
            ["-C", f"{root}/a", "config", "--get", "remote.up.url"] in git.calls,
            equal_to(True),
        )


def git_in(where: pathlib.Path, *args: str) -> str:
    """Run a real ``git`` in a directory.

    Args:
        where: the directory.
        *args: the git command and its arguments.

    Returns:
        What it printed.
    """
    return subprocess.run(
        ["git", "-C", str(where), "-c", "user.name=t", "-c", "user.email=t@t", *args],
        check=True,
        capture_output=True,
        text=True,
    ).stdout


class Detached(unittest.TestCase):
    """A detached worktree is judged by what it holds, in a real repository."""

    def worktree(self) -> tuple[pathlib.Path, pathlib.Path]:
        """Make a remote, its clone and a worktree detached at the remote's tip.

        Returns:
            The directory of worktrees and the worktree in it.
        """
        base = scratch(self)
        remote, home, root = base / "remote", base / "home", base / "root"
        remote.mkdir()
        root.mkdir()
        git_in(remote, "init", "-q", "-b", "main")
        git_in(remote, "commit", "-q", "--allow-empty", "-m", "first")
        git_in(base, "clone", "-q", str(remote), str(home))
        git_in(home, "worktree", "add", "-q", "--detach", str(root / "a"), "origin/main")
        return root, root / "a"

    def clean(self, root: pathlib.Path, *flags: str) -> tuple[int, str]:
        """Run the command with real ``git``.

        Args:
            root: the directory of worktrees.
            *flags: more of the command line.

        Returns:
            The status and what it printed.
        """
        git = functools.partial(hub.call_program, "git")
        return run(
            cli.main, "clean-worktrees", "o/r", str(root), *flags, call=Gh(text=pulls()), git=git
        )

    def test_a_clean_one_at_the_tip_of_a_remote_branch_goes(self) -> None:
        """It is listed, and removed with ``--no-dry-run``."""
        root, tree = self.worktree()
        assert_that(self.clean(root), equal_to((0, f"{tree}: would remove\n")))
        assert_that(tree.exists(), equal_to(True))
        assert_that(self.clean(root, "--no-dry-run"), equal_to((0, f"{tree}: removed\n")))
        assert_that(tree.exists(), equal_to(False))

    def test_changes_or_a_commit_no_remote_has_keep_it(self) -> None:
        """A dirty tree and a tip on no remote branch are said."""
        root, tree = self.worktree()
        (tree / "x").write_text("x")
        assert_that(
            self.clean(root, "--no-dry-run"),
            equal_to((0, f"{tree}: kept: its tree is not clean\n")),
        )
        git_in(tree, "add", "x")
        git_in(tree, "commit", "-q", "-m", "second")
        assert_that(
            self.clean(root, "--no-dry-run"),
            equal_to((0, f"{tree}: kept: its branch has commits no remote has\n")),
        )
        assert_that(tree.exists(), equal_to(True))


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

    def test_what_was_removed_is_said_before_a_later_error(self) -> None:
        """Each line is printed when its directory is done, before the next one."""
        root = scratch(self)
        worktrees_in(root, "ab")
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(KeyError):
            cli.main(
                ["clean-worktrees", "o/r", str(root), "--no-dry-run"],
                Gh(text=pulls()),
                Git(trees={"a": Tree()}),
            )
        assert_that(out.getvalue(), equal_to(f"{root}/a: removed\n"))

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
        assert_that(arguments.CLEAN_EPILOG, contains_string("files git ignores"))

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
