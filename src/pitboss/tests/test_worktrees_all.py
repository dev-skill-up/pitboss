"""clean-worktrees removes everything in its directory but what is in use or named."""

import functools
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, contains_string, equal_to, instance_of

from pitboss import (
    arguments,
    cli,
    hub,
    machine,
    outcomes,
    worktree_kept,
    worktree_states,
    worktrees,
)
from pitboss.kinds import Action as Verb

from .cliworld import fake, run

GIT = functools.partial(hub.call_program, "git")
SECRET = "hunter2-token-value"


def no_gh(args: Sequence[str]) -> str:
    """Stand for ``gh``: the command reads no PR, so any call is an error.

    Args:
        args: the arguments of ``gh``.

    Raises:
        AssertionError: always.
    """
    raise AssertionError(f"gh was called with {args}")  # pragma: no cover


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
        env={**os.environ, "TMPDIR": str(where)},
    ).stdout


def scratch(case: unittest.TestCase) -> pathlib.Path:
    """Make a directory that goes when the test ends.

    Args:
        case: the test.

    Returns:
        The directory.
    """
    holder = tempfile.TemporaryDirectory()
    case.addCleanup(holder.cleanup)
    return pathlib.Path(holder.name).resolve()


def world(case: unittest.TestCase) -> tuple[pathlib.Path, pathlib.Path]:
    """Make a directory holding every kind of entry, real git where git is named.

    Args:
        case: the test.

    Returns:
        The directory of worktrees, and the repository the worktrees belong to.
    """
    parent = scratch(case)
    remote, home, root = parent / "remote", parent / "home", parent / "root"
    for directory in (remote, root):
        directory.mkdir()
    steps = [
        (remote, ("init", "-q", "-b", "main")),
        (remote, ("commit", "-q", "--allow-empty", "-m", "first")),
        (parent, ("clone", "-q", str(remote), str(home))),
        (home, ("worktree", "add", "-q", "-b", "work", str(root / "dirty"))),
        (root / "dirty", ("commit", "-q", "--allow-empty", "-m", "unpushed")),
        (home, ("worktree", "add", "-q", "--detach", str(root / "clean"), "main")),
        (parent, ("clone", "-q", str(remote), str(root / "clone"))),
    ]
    for where, args in steps:
        git_in(where, *args)
    for name in ("plain", "orphan"):
        (root / name).mkdir()
    files = {
        "dirty/x": "x",
        "clone/y": "y",
        "plain/z": "z",
        "orphan/.git": "gitdir: /nowhere/.git/worktrees/o\n",
    }
    for name, text in files.items():
        (root / name).write_text(text)
    return root, home


def clean(root: pathlib.Path, *flags: str) -> tuple[int, str]:
    """Run ``clean-worktrees`` with real ``git`` and no ``gh``.

    Args:
        root: the directory of worktrees.
        *flags: more of the command line.

    Returns:
        The status and what it printed.
    """
    return run(
        cli.main, "clean-worktrees", "o/r", str(root), *flags, call=no_gh, git=GIT
    )


def left(root: pathlib.Path) -> Sequence[str]:
    """List what is left in a directory.

    Args:
        root: the directory.

    Returns:
        The names of its entries, sorted.
    """
    return sorted(entry.name for entry in root.iterdir())


class Everything(unittest.TestCase):
    """Whatever the directory holds goes, with no judgment of its work."""

    def test_a_dry_run_lists_every_entry_and_removes_none(self) -> None:
        """Each is said as would be removed."""
        root, _ = world(self)
        before = left(root)
        code, out = clean(root)
        assert_that((code, left(root)), equal_to((0, before)))
        for name in before:
            assert_that(out, contains_string(f"{root / name}: would remove\n"))

    def test_a_clone_a_dirty_worktree_an_orphan_and_a_plain_directory_go(self) -> None:
        """Uncommitted files and unpushed commits keep nothing."""
        root, home = world(self)
        code, out = clean(root, "--no-dry-run")
        assert_that((code, left(root)), equal_to((0, [])))
        assert_that(out, contains_string(f"{root / 'dirty'}: removed\n"))
        listed = git_in(home, "worktree", "list", "--porcelain")
        assert_that("dirty" in listed, equal_to(False))

    def test_a_symbolic_link_is_kept_and_its_target_is_not_touched(self) -> None:
        """A link is not followed."""
        root, _ = world(self)
        target = scratch(self)
        (target / "keep").write_text("k")
        (root / "link").symlink_to(target)
        code, out = clean(root, "--no-dry-run")
        assert_that((code, left(root)), equal_to((0, ["link"])))
        assert_that(out, contains_string(f"{root / 'link'}: kept: a symbolic link\n"))
        assert_that((target / "keep").exists(), equal_to(True))


class InUse(unittest.TestCase):
    """A directory a process runs in is kept."""

    def test_a_real_child_process_inside_keeps_it(self) -> None:
        """The child's working directory is below the entry."""
        root, _ = world(self)
        inside = root / "plain" / "deep"
        inside.mkdir()
        child = subprocess.Popen(
            [sys.executable, "-c", "input()"], cwd=inside, stdin=subprocess.PIPE
        )
        self.addCleanup(child.wait)
        self.addCleanup(child.communicate, b"\n")
        code, out = clean(root, "--no-dry-run")
        assert_that((code, left(root)), equal_to((0, ["plain"])))
        assert_that(
            out, contains_string(f"{root / 'plain'}: kept: a process runs in it\n")
        )


class Named(unittest.TestCase):
    """A directory the environment file names is kept, and no value is printed."""

    def test_a_path_or_a_path_entry_keeps_the_directory_that_holds_it(self) -> None:
        """The file's values are not printed."""
        root, _ = world(self)
        env = scratch(self) / "quire.env"
        env.write_text(
            f"TOKEN={SECRET}\n"
            f"export HOME_DIR='{root / 'plain'}'\n"
            f'PATH="/usr/bin:{root / "clone" / "bin"}:/bin"\n'
            "# comment\n\nNOEQUALS\n"
        )
        code, out = clean(root, "--no-dry-run", "--keep-env-file", str(env))
        assert_that((code, left(root)), equal_to((0, ["clone", "plain"])))
        said = "kept: its path is named by the environment file\n"
        assert_that(out, contains_string(f"{root / 'plain'}: {said}"))
        assert_that(out, contains_string(f"{root / 'clone'}: {said}"))
        assert_that(SECRET in out, equal_to(False))
        assert_that("/usr/bin" in out, equal_to(False))


def naming(case: unittest.TestCase, path: pathlib.Path) -> pathlib.Path:
    """Write an environment file that names one path.

    Args:
        case: the test.
        path: the path.

    Returns:
        The file.
    """
    env = scratch(case) / "e.env"
    env.write_text(f"K={path}\n")
    return env


class Failing(unittest.TestCase):
    """What goes wrong is said and fails the command."""

    def test_an_environment_file_that_cannot_be_read_removes_nothing(self) -> None:
        """The file's name is said, and nothing is removed."""
        root, _ = world(self)
        before = left(root)
        missing = scratch(self) / "none.env"
        code, out = clean(root, "--no-dry-run", "--keep-env-file", str(missing))
        assert_that((code, left(root)), equal_to((1, before)))
        assert_that(
            out, contains_string(f"{missing}: cannot read the environment file")
        )

    def test_a_removal_the_system_refuses_is_said_and_fails_the_command(self) -> None:
        """An entry that goes while the command runs is a failure of its own."""
        state = worktree_states.WorktreeStale(
            repo="o/r", path=str(scratch(self) / "no")
        )
        done = worktrees.run(
            worktrees.Hands(git=GIT, delete=worktrees.delete_tree), state
        )
        assert_that(done, instance_of(outcomes.Failed))
        assert_that(worktrees.said(done, "removed"), contains_string("failed: "))

    def test_the_command_reports_the_failure(self) -> None:
        """A directory that fails to go makes the status 1 and the rest still go."""
        root, _ = world(self)

        def refuse(path: pathlib.Path) -> None:
            raise outcomes.Failure.of(status=2, message="refused", printed="no")

        options = arguments.command_line(cli.REPO_COMMANDS).parse_args(
            ["clean-worktrees", "o/r", str(root)]
        )
        code = worktrees.report(
            options,
            root,
            worktrees.Keeping(cwds=[], named=frozenset()),
            (worktrees.Hands(git=worktrees.dry, delete=refuse), "removed"),
        )
        assert_that(code, equal_to(1))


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

    def sweep(self, root: pathlib.Path, *flags: str) -> str:
        """Run ``next`` on the directory, with real ``git``.

        Args:
            root: the directory.
            *flags: more of the command line.

        Returns:
            What it printed.
        """
        argv = ("next", "--repo", "o/r", "--worktrees", str(root), *flags)
        return run(cli.main, *argv, call=sweep_gh, git=GIT)[1]

    def test_next_names_each_entry_nothing_keeps_and_carries_the_file(self) -> None:
        """A named one has no line; the others have the action and the flag."""
        root, _ = world(self)
        env = naming(self, root / "plain")
        out = self.sweep(root, "--keep-env-file", str(env))
        assert_that(out, contains_string(f"REMOVE_WORKTREE: {root / 'clone'}: "))
        assert_that(out, contains_string(f"--keep-env-file {env} removes it"))
        assert_that(f"{root / 'plain'}" in out, equal_to(False))

    def test_next_reads_no_worktrees_it_is_not_given_or_a_file_it_cannot(self) -> None:
        """No directory, or an unreadable file, gives no line."""
        root, _ = world(self)
        none = run(cli.main, "next", "--repo", "o/r", call=sweep_gh, git=GIT)[1]
        assert_that("worktree_stale" in none, equal_to(False))
        broken = self.sweep(root, "--keep-env-file", "/nonexistent/e.env")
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


def sweep_gh(args: Sequence[str]) -> str:
    """Answer ``gh`` for ``next``: the world of ``fake``.

    Args:
        args: the arguments of ``gh``.

    Returns:
        The answer for the path asked.
    """
    return fake()(args)
