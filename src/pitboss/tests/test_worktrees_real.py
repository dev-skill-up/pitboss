"""clean-worktrees on real git repositories: a detached worktree holds nothing."""

import functools
import os
import pathlib
import subprocess
import tempfile
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, contains_string, equal_to

from pitboss import cli, hub, machine, outcomes, worktree_states, worktrees
from pitboss.kinds import Action as Verb

from .cliworld import fake, run

GIT = functools.partial(hub.call_program, "git")
PULLS_AND_REPO = ("repos/o/r/pulls?state=open", "repos/o/r")


def gh(args: Sequence[str]) -> str:
    """Answer ``gh``: no open PRs, and ``main`` as the default branch.

    Args:
        args: the arguments of ``gh``.

    Returns:
        The answer for the path asked.
    """
    return "[[]]" if "pulls" in args[-1] else '[{"default_branch": "main"}]'


def git_in(where: pathlib.Path, *args: str) -> str:
    """Run a real ``git`` in a directory.

    Args:
        where: the directory; also git's temporary directory, since nox's own is a
            relative path that no directory but the repository's root resolves.
        *args: the git command and its arguments.

    Returns:
        What it printed.
    """
    return subprocess.run(
        ["git", "-C", str(where), "-c", "user.name=t", "-c", "user.email=t@t", *args],
        check=True,
        capture_output=True,
        text=True,
        env={**os.environ, "TMPDIR": str(where)},
    ).stdout


def detached_worktree(case: unittest.TestCase) -> tuple[pathlib.Path, pathlib.Path]:
    """Make a remote, its clone and a worktree detached at the remote's tip.

    Args:
        case: the test.

    Returns:
        The directory of worktrees and the worktree in it.
    """
    holder = tempfile.TemporaryDirectory()
    case.addCleanup(holder.cleanup)
    parent = pathlib.Path(holder.name)
    remote, home, root = parent / "remote", parent / "home", parent / "root"
    for directory in (remote, root):
        directory.mkdir()
    git_in(remote, "init", "-q", "-b", "main")
    git_in(remote, "commit", "-q", "--allow-empty", "-m", "first")
    git_in(parent, "clone", "-q", str(remote), str(home))
    tree = root / "a"
    git_in(home, "worktree", "add", "-q", "--detach", str(tree), "origin/main")
    return root, tree


def clean_for_real(root: pathlib.Path, *flags: str) -> tuple[int, str]:
    """Run the command with real ``git``.

    Args:
        root: the directory of worktrees.
        *flags: more of the command line.

    Returns:
        The status and what it printed.
    """
    argv = ("clean-worktrees", "o/r", str(root), *flags)
    return run(cli.main, *argv, call=gh, git=GIT)


def kept_says(case: unittest.TestCase, root: pathlib.Path, reason: str) -> None:
    """Assert that a run that removes keeps the worktree and says why.

    Args:
        case: the test.
        root: the directory of worktrees.
        reason: what is said after ``kept:``.
    """
    tree = root / "a"
    said = clean_for_real(root, "--no-dry-run")
    assert_that(
        (said, tree.exists()), equal_to(((0, f"{tree}: kept: {reason}\n"), True))
    )


class Detached(unittest.TestCase):
    """A detached worktree is judged by what it holds, in a real repository."""

    def test_a_clean_one_at_the_tip_of_a_remote_branch_goes(self) -> None:
        """It is listed, and removed with ``--no-dry-run``."""
        root, tree = detached_worktree(self)
        listed = clean_for_real(root)
        assert_that(
            (listed, tree.exists()), equal_to(((0, f"{tree}: would remove\n"), True))
        )
        removed = clean_for_real(root, "--no-dry-run")
        assert_that(
            (removed, tree.exists()), equal_to(((0, f"{tree}: removed\n"), False))
        )

    def test_the_machine_answers_the_remove_action_for_it(self) -> None:
        """The stale worktree's tag has the action, run through the machine."""
        _, tree = detached_worktree(self)
        state = worktree_states.WorktreeStale(repo="o/r", path=str(tree))
        assert_that(machine.next_rule(state).do, equal_to(Verb.REMOVE_WORKTREE))
        done = worktrees.run(GIT, state)
        absent = (done, tree.exists())
        assert_that(absent, equal_to((outcomes.Done(do=Verb.REMOVE_WORKTREE), False)))

    def test_a_dirty_tree_keeps_it(self) -> None:
        """Changes are said, and the worktree stays."""
        root, tree = detached_worktree(self)
        (tree / "x").write_text("x")
        kept_says(self, root, "its tree is not clean")

    def test_a_tip_on_no_remote_branch_keeps_it(self) -> None:
        """A commit no remote has is said, and the worktree stays."""
        root, tree = detached_worktree(self)
        git_in(tree, "commit", "-q", "--allow-empty", "-m", "second")
        kept_says(self, root, "its branch has commits no remote has")


def sweep_gh(args: Sequence[str]) -> str:
    """Answer ``gh`` for ``next``: the world of ``fake``, and no open PR.

    Args:
        args: the arguments of ``gh``.

    Returns:
        The answer for the path asked.
    """
    return gh(args) if args[-1] in PULLS_AND_REPO else fake()(args)


def sweep_says(root: pathlib.Path) -> str:
    """Run ``next`` on the repository with the directory of worktrees, real ``git``.

    Args:
        root: the directory of worktrees.

    Returns:
        What it printed.
    """
    argv = ("next", "--repo", "o/r", "--worktrees", str(root))
    return run(cli.main, *argv, call=sweep_gh, git=GIT)[1]


def act_on(tree: pathlib.Path) -> tuple[int, str]:
    """Run ``act-worktree`` on a worktree, real ``git``.

    Args:
        tree: the worktree.

    Returns:
        The status and what it printed.
    """
    return run(cli.main, "act-worktree", "o/r", str(tree), call=gh, git=GIT)


class Sweeping(unittest.TestCase):
    """The sweep's own output names a finished worktree, and ``act`` removes it."""

    def test_next_says_a_worktree_that_holds_nothing_and_its_action(self) -> None:
        """A clean tree has the machine's action on its line, a dirty one none."""
        for dirty in (False, True):
            with self.subTest(dirty=dirty):
                root, tree = detached_worktree(self)
                if dirty:
                    (tree / "x").write_text("x")
                said = f"REMOVE_WORKTREE: {tree}: " in sweep_says(root)
                assert_that(said, equal_to(not dirty))

    def test_act_removes_it_or_leaves_what_holds_something(self) -> None:
        """The action the line names is run on a clean tree; a dirty one stays."""
        for dirty, status, said in (
            (False, 0, "Done(do=<Action.REMOVE_WORKTREE"),
            (True, 1, "its tree is not clean"),
        ):
            with self.subTest(dirty=dirty):
                _, tree = detached_worktree(self)
                if dirty:
                    (tree / "x").write_text("x")
                code, out = act_on(tree)
                assert_that((code, tree.exists()), equal_to((status, dirty)))
                assert_that(out, contains_string(said))
