"""A clone that a kept linked worktree belongs to is kept (pitboss#721).

clean-worktrees and act-worktree once removed such a clone: the linked worktree the
environment file named was kept, and its ``.git`` file then pointed into a gitdir that
was gone.
"""

import pathlib
import shutil
import unittest

from hamcrest import assert_that, contains_string, equal_to

from pitboss import cli

from .cliworld import run
from .worktreeworld import GIT, git_in, left, naming, no_gh, world


def pitboss(*argv: str) -> tuple[int, str]:
    """Run a command of pitboss with real ``git`` and no ``gh``.

    Args:
        *argv: the command line.

    Returns:
        The status and what it printed.
    """
    return run(cli.main, *argv, call=no_gh, git=GIT)


def linked_named(case: unittest.TestCase, root: pathlib.Path) -> pathlib.Path:
    """Add a linked worktree of the directory's clone, beside it (pitboss#721).

    Args:
        case: the test.
        root: the directory of worktrees.

    Returns:
        The environment file that names the linked worktree.
    """
    git_in(root / "clone", "worktree", "add", "-q", str(root / "linked"))
    return naming(case, root / "linked")


def act(path: pathlib.Path, *flags: str) -> tuple[int, bool, str]:
    """Run ``act-worktree`` on one directory with real ``git`` and no ``gh``.

    Args:
        path: the directory.
        *flags: more of the command line.

    Returns:
        The status, whether the directory is still there, and what it printed.
    """
    code, out = pitboss("act-worktree", "o/r", str(path), *flags)
    return code, path.exists(), out


DEPENDED = "kept: a kept worktree depends on it"


class Depended(unittest.TestCase):
    """A clone whose linked worktree is kept is kept too (pitboss#721)."""

    def test_clean_keeps_the_clone_a_named_linked_worktree_depends_on(self) -> None:
        """Removing it would leave the kept worktree with a dead gitdir."""
        root, _ = world(self)
        env = linked_named(self, root)
        code, out = pitboss(
            "clean-worktrees",
            "o/r",
            str(root),
            "--no-dry-run",
            "--keep-env-file",
            str(env),
        )
        assert_that((code, left(root)), equal_to((0, ["clone", "linked"])))
        assert_that(out, contains_string(f"{root / 'clone'}: {DEPENDED}\n"))
        assert_that(git_in(root / "linked", "status", "--short"), equal_to(""))

    def test_act_keeps_the_clone_until_the_worktree_is_removed_first(self) -> None:
        """With the linked worktree removed first, the clone is stale again."""
        root, _ = world(self)
        env = linked_named(self, root)
        keep = ("--keep-env-file", str(env))
        code, there, out = act(root / "clone", *keep)
        assert_that((code, there, DEPENDED in out), equal_to((1, True, True)))
        assert_that(act(root / "linked")[:2], equal_to((0, False)))
        assert_that(act(root / "clone", *keep)[:2], equal_to((0, False)))

    def test_the_sweep_names_no_line_for_the_clone(self) -> None:
        """``next --worktrees`` reads the same keeping, so the clone has no line."""
        root, _ = world(self)
        env = linked_named(self, root)
        flags = ("--worktrees", str(root), "--keep-env-file", str(env))
        out = run(cli.main, "next", "--repo", "o/r", *flags, git=GIT)[1]
        assert_that(f"{root / 'clone'}:" in out, equal_to(False))
        assert_that(
            out,
            contains_string(
                f"{root / 'plain'}: worktree_stale, no process runs in it, no file "
                "names it and no kept worktree depends on it; "
            ),
        )

    def test_a_worktree_deleted_by_hand_or_an_unreadable_record_keeps_nothing(
        self,
    ) -> None:
        """A record whose worktree is gone, or that cannot be read, is no keeper."""
        root, _ = world(self)
        env = linked_named(self, root)
        records = root / "clone" / ".git" / "worktrees"
        (records / "broken" / "gitdir").mkdir(parents=True)
        shutil.rmtree(root / "linked")
        code, out = pitboss(
            "clean-worktrees", "o/r", str(root), "--keep-env-file", str(env)
        )
        assert_that(code, equal_to(0))
        assert_that(out, contains_string(f"{root / 'clone'}: would remove\n"))
