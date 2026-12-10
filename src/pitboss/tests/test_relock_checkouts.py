"""A relock's pins-check runs in a clone and names the clones of its pins (#688).

``bats pins-check`` refuses to run without ``--compiler`` and ``--repository``, and
reads the PR's history from the clone it runs in: ``act`` takes both and passes
them, refuses a relock without them or outside a clone before anything runs, and
unshallows a shallow clone in its fetch (keyword: relock-checkouts).
"""

import unittest
from collections.abc import Sequence

from pitboss import ambients, cli
from pitboss.runner import Runner

from . import cliworld
from . import doubles as dbl
from .patterns import has, same

CHECKOUTS = ("--compiler", "/w/bats", "--repository", "/w/repository-prototype")


def relocked(
    named: Sequence[str], git: Runner, bats: Runner
) -> tuple[int, str, Sequence[Sequence[str]]]:
    """Act on the green relock PR with the checkouts named and the programs given.

    Args:
        named: the checkouts on the command line.
        git: the ``git`` it runs.
        bats: the ``bats`` it runs.

    Returns:
        The exit status, what it printed and what it wrote to GitHub.
    """
    gh = cliworld.fake(runs=cliworld.answers(cliworld.relock_pull()))
    ambient = ambients.Ambient(
        shell=lambda line: "", bats=bats, now=lambda: cliworld.NOW
    )
    code, out = cliworld.run(
        lambda argv, call, run_git: cli.main(argv, call, run_git, ambient),
        *("act", "o/r", "3", *named),
        call=gh,
        git=git,
    )
    return code, out, gh.written


def refused(named: Sequence[str], git: Runner, said: str) -> None:
    """Assert that the relock is refused before ``bats`` runs, and nothing is written.

    Args:
        named: the checkouts on the command line.
        git: the ``git`` it runs.
        said: what the refusal says.
    """
    bats = dbl.Program()
    code, out, written = relocked(named, git, bats)
    same((code, bats.ran, written), (1, [], []))
    has(out, "Refused(do=<Action.MERGE_RELOCK")
    has(out, said)


class TestRelockCheckouts(unittest.TestCase):
    """The clones a relock's pins-check runs in and looks its pins up in."""

    def test_a_shallow_clone_is_made_whole_by_the_fetch(self) -> None:
        """The merge base of the base and the head is in the clone (pitboss#688)."""
        git = dbl.Program(answer="true\n")
        code, _, _ = relocked(CHECKOUTS, git, dbl.Program())
        same(code, 0)
        same(git.ran[1], ["fetch", "--unshallow", "origin", "main", "pull/3/head"])

    def test_a_relock_without_the_compiler_is_refused(self) -> None:
        """``bats pins-check`` looks a pin of bats up in a clone of bats."""
        named = CHECKOUTS[2:]
        refused(named, dbl.Program(), "--compiler <dir>, a clone of bats-lang/bats")

    def test_a_relock_without_the_repository_is_refused(self) -> None:
        """``bats pins-check`` looks a pin of the packages up in their clone."""
        named = CHECKOUTS[:2]
        said = "--repository <dir>, a clone of bats-lang/repository-prototype"
        refused(named, dbl.Program(), said)

    def test_a_relock_with_neither_says_both_and_runs_no_git(self) -> None:
        """Both are said at once, and nothing is fetched."""
        git = dbl.Program()
        refused((), git, "--compiler <dir>, a clone of bats-lang/bats; --repository")
        same(git.ran, [])

    def test_a_relock_outside_a_clone_is_refused(self) -> None:
        """The check reads the PR's history from the directory it is run in."""
        git = dbl.Program(status=128, message="fatal: not a git repository")
        said = "run it in a clone of o/r (fatal: not a git repository)"
        refused(CHECKOUTS, git, said)
