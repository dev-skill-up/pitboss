"""The sweep and the pieces that read what keeps a directory (clean-worktrees)."""

import pathlib
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, contains_string, equal_to

from pitboss import arguments, cli, machine, worktree_kept, worktree_states
from pitboss.kinds import Action as Verb

from .cliworld import fake, run
from .worktreeworld import GIT, naming, no_gh, scratch, world


def sweep_gh(args: Sequence[str]) -> str:
    """Answer ``gh`` for ``next``: the world of ``fake``.

    Args:
        args: the arguments of ``gh``.

    Returns:
        The answer for the path asked.
    """
    return fake()(args)


def sweep(root: pathlib.Path, *flags: str) -> str:
    """Run ``next`` on the directory, with real ``git``.

    Args:
        root: the directory.
        *flags: more of the command line.

    Returns:
        What it printed.
    """
    argv = ("next", "--repo", "o/r", "--worktrees", str(root), *flags)
    return run(cli.main, *argv, call=sweep_gh, git=GIT)[1]


class Reading(unittest.TestCase):
    """The pieces that read the environment file and the processes."""

    def test_only_absolute_paths_of_values_are_named(self) -> None:
        """Keys, comments, quotes and words are not paths."""
        text = (
            "# /commented\nA=/a/b/../c\nexport B='/d:/e'\nC=word\nD=\n/f=g\n"
            'E="x /h"\n'
        )
        assert_that(
            worktree_kept.named_paths(text), equal_to({"/a/c", "/d", "/e", "/h"})
        )

    def test_a_directory_holds_itself_and_what_is_below_it_only(self) -> None:
        """A sibling with the same prefix is not held."""
        held = [
            worktree_kept.holds("/a/b", p) for p in ("/a/b", "/a/b/c", "/a/bc", "/a")
        ]
        assert_that(held, equal_to([True, True, False, False]))

    def test_a_process_that_ended_or_is_not_ours_is_skipped(self) -> None:
        """A link that cannot be read is no directory."""
        proc = scratch(self)
        (proc / "1").mkdir()
        (proc / "1" / "cwd").symlink_to("/somewhere")
        (proc / "2").mkdir()
        (proc / "2" / "cwd").mkdir()
        assert_that(worktree_kept.working_directories(proc), equal_to(["/somewhere"]))


class Sweeping(unittest.TestCase):
    """The sweep names what nothing keeps, and ``act-worktree`` removes it."""

    def test_next_names_each_entry_nothing_keeps_and_carries_the_file(self) -> None:
        """A named one has no line; the others have the action and the flag."""
        root, _ = world(self)
        env = naming(self, root / "plain")
        out = sweep(root, "--keep-env-file", str(env))
        assert_that(out, contains_string(f"REMOVE_WORKTREE: {root / 'clone'}: "))
        assert_that(out, contains_string(f"--keep-env-file {env} removes it"))
        assert_that(f"{root / 'plain'}" in out, equal_to(False))

    def test_next_names_no_directory_that_is_no_git_checkout(self) -> None:
        """A plain and a dot directory have no line; every checkout keeps its own."""
        root, _ = world(self)
        (root / ".dotdir").mkdir()
        out = sweep(root)
        names = ("plain", ".dotdir", "clone", "orphan", "clean", "dirty")
        listed = {n for n in names if f"REMOVE_WORKTREE: {root / n}: " in out}
        assert_that(listed, equal_to({"clone", "orphan", "clean", "dirty"}))

    def test_next_reads_no_worktrees_it_is_not_given_or_a_file_it_cannot(self) -> None:
        """No directory, or an unreadable file, gives no line."""
        root, _ = world(self)
        none = run(cli.main, "next", "--repo", "o/r", call=sweep_gh, git=GIT)[1]
        assert_that("worktree_stale" in none, equal_to(False))
        broken = sweep(root, "--keep-env-file", "/nonexistent/e.env")
        assert_that("worktree_stale" in broken, equal_to(False))

    def test_act_removes_what_nothing_keeps_and_leaves_the_rest(self) -> None:
        """A kept one is said and the status is 1; a free one goes."""
        root, _ = world(self)
        env = naming(self, root / "plain")
        free = ("act-worktree", "o/r", str(root / "dirty"), "--keep-env-file", str(env))
        named = (
            "act-worktree",
            "o/r",
            str(root / "plain"),
            "--keep-env-file",
            str(env),
        )
        went = run(cli.main, *free, call=no_gh, git=GIT)
        stayed = run(cli.main, *named, call=no_gh, git=GIT)
        assert_that((went[0], (root / "dirty").exists()), equal_to((0, False)))
        assert_that((stayed[0], (root / "plain").exists()), equal_to((1, True)))
        assert_that(stayed[1], contains_string("kept: its path is named by the"))
        broken = run(
            cli.main, *named[:3], "--keep-env-file", "/no/e", call=no_gh, git=GIT
        )
        assert_that(broken[0], equal_to(1))

    def test_act_says_a_failed_removal(self) -> None:
        """A path that is not there fails, and the command says so."""
        code, out = run(
            cli.main,
            "act-worktree",
            "o/r",
            str(scratch(self) / "gone"),
            call=no_gh,
            git=GIT,
        )
        assert_that(code, equal_to(1))
        assert_that(out, contains_string("Failed"))

    def test_the_machine_answers_the_remove_action_for_it(self) -> None:
        """The tag has the action; the line it prints is the sweep's."""
        state = worktree_states.WorktreeStale(repo="o/r", path="/x")
        assert_that(machine.next_rule(state).do, equal_to(Verb.REMOVE_WORKTREE))
        assert_that(
            worktree_states.brief(state), contains_string("act-worktree o/r /x removes")
        )

    def test_the_command_line_names_the_flag(self) -> None:
        """Each of the three commands takes it."""
        parser = arguments.command_line(cli.REPO_COMMANDS)
        for argv in (
            ["clean-worktrees", "o/r", "d"],
            ["next", "--repo", "o/r"],
            ["act-worktree", "o/r", "p"],
        ):
            got = parser.parse_args([*argv, "--keep-env-file", "f"]).keep_env_file
            assert_that(got, equal_to("f"))
            assert_that(parser.parse_args(argv).keep_env_file, equal_to(""))
