"""clean-worktrees removes everything in its directory but what is in use or named."""

import pathlib
import subprocess
import sys
import unittest

from hamcrest import assert_that, contains_string, equal_to, instance_of

from pitboss import arguments, cli, outcomes, worktree_states, worktrees

from .cliworld import run
from .worktreeworld import GIT, SECRET, git_in, left, no_gh, scratch, world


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
