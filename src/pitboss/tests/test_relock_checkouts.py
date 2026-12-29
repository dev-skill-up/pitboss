"""A relock's pins-check runs in a clone and names the clones of its pins (#688).

``bats pins-check`` refuses to run without ``--compiler`` and ``--repository``, and
reads the PR's history from the clone it runs in: ``act`` takes both and passes
them, refuses a relock without them or outside a clone before anything runs, and
unshallows a shallow clone in its fetch (keyword: relock-checkouts). The package
repository is looked at in a worktree of the clone at the head's
``.github/repository-version``, with ``tools/pin-audit`` built there, so a workflow
the relock wrote from that commit's template is judged by it (pitboss#705).
"""

import functools
import unittest
from collections.abc import Sequence

from pitboss import ambients, cli, outcomes
from pitboss.runner import Runner

from . import cliworld, world
from . import doubles as dbl
from .patterns import has, same

CLONE = "/w/repository-prototype"
CHECKOUTS = ("--compiler", "/w/bats", "--repository", CLONE)
# The commit the relock's head pins, and the worktree of the clone at it (#705).
PIN = "5d2a5e52b0e01476ecfb8041a8c4ca6c01a1fcb4"
AT = f"{CLONE}-at-{PIN[:12]}"
SHOW = f"show {world.HEAD}:.github/repository-version"
THERE = f"-C {AT} rev-parse HEAD"
ADD = ["-C", CLONE, "worktree", "add", "--detach", AT, PIN]
AUDIT_BUILD = [f"{AT}/tools/pin-audit", "build", "--only", "debug", "--only", "native"]
BUILT = [[*AUDIT_BUILD, "--repository", AT]]
# The fetch of the compiler's main, where a relock's bats pin is looked up (#761).
COMPILER_FETCH = ["-C", "/w/bats", "fetch", "origin", "main"]
CHECKED = ["pins-check", "origin/main", world.HEAD, "--compiler", "/w/bats"]


def missing(message: str) -> outcomes.Failure:
    """Fail as git does when a directory or a file is not there.

    Args:
        message: what git says.

    Returns:
        The failure.
    """
    return outcomes.Failure.of(status=128, message=message)


def relocked(
    named: Sequence[str],
    git: Runner,
    bats: Runner,
    built: Runner | None = None,
) -> tuple[int, str, Sequence[Sequence[str]]]:
    """Act on the green relock PR with the checkouts named and the programs given.

    Args:
        named: the checkouts on the command line.
        git: the ``git`` it runs.
        bats: the ``bats`` it runs.
        built: the ``bats`` it runs in a directory, one that succeeds by default.

    Returns:
        The exit status, what it printed and what it wrote to GitHub.
    """
    gh = cliworld.fake(runs=cliworld.answers(cliworld.relock_pull()))
    ambient = ambients.Ambient(
        shell=lambda line: "",
        bats=bats,
        bats_in=functools.partial(dbl.in_directory, built or dbl.Scripted()),
        now=lambda: cliworld.NOW,
    )
    code, out = cliworld.run(
        cli.main,
        *("act", "o/r", "3", *named),
        call=gh,
        git=git,
        ambient=ambient,
    )
    return code, out, gh.written


def pinned(
    git: Runner, built: Runner | None = None
) -> tuple[int, str, Sequence[Sequence[str]], Sequence[Sequence[str]]]:
    """Act on the relock whose head pins ``PIN``, with ``git`` answering as given.

    Args:
        git: the ``git`` it runs.
        built: the ``bats`` it runs in a directory, one that succeeds by default.

    Returns:
        The exit status, what it printed, what it wrote to GitHub and what ``bats``
        ran.
    """
    bats = dbl.Program()
    code, out, written = relocked(CHECKOUTS, git, bats, built)
    return code, out, written, bats.ran


def scripted(**answers: str | outcomes.Failure) -> dbl.Recording:
    """Make the ``git`` of a clone whose head pins ``PIN``.

    Args:
        **answers: further answers, by ``SHOW`` or ``THERE`` as the key ``show`` or
            ``there``, or by any command line under its own name.

    Returns:
        The ``git``.
    """
    keys = {"show": SHOW, "there": THERE}
    table = {SHOW: f"{PIN}\n", **{keys.get(k, k): v for k, v in answers.items()}}
    return dbl.Scripted(answers=table)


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

    def test_the_compiler_is_fetched_before_its_pins_are_looked_up(self) -> None:
        """A pin newer than the clone's last fetch is a commit of it (pitboss#761)."""
        calls: list[Sequence[str]] = []
        git = dbl.Program(ran=calls)
        code, _, _ = relocked(CHECKOUTS, git, dbl.Program(ran=calls))
        same(code, 0)
        looked_up = [*CHECKED, "--repository", CLONE]
        same(
            [x for x in calls if x in (COMPILER_FETCH, looked_up)],
            [COMPILER_FETCH, looked_up],
        )

    def test_a_compiler_that_cannot_be_fetched_is_a_failure(self) -> None:
        """The check is not run against a clone that may be stale (pitboss#761)."""
        cannot = missing("fatal: 'origin' does not appear to be a git repository")
        git = dbl.Scripted(answers={" ".join(COMPILER_FETCH): cannot})
        code, out, written, checked = pinned(git)
        same((code, checked, written), (1, [], []))
        has(out, "Failed(do=<Action.MERGE_RELOCK")
        has(out, "'origin' does not appear to be a git repository")


class TestRelockRepositoryAtPin(unittest.TestCase):
    """The package repository is judged at the head's ``repository-version`` (#705)."""

    def test_a_worktree_is_made_at_the_pin_and_the_audit_built_there(self) -> None:
        """The check names the worktree, after its ``tools/pin-audit`` is built."""
        git = scripted(there=missing("fatal: cannot change to"))
        built = dbl.Scripted()
        code, out, _, checked = pinned(git, built)
        same(code, 0)
        has(out, "Done(do=<Action.MERGE_RELOCK")
        fetched = ["-C", CLONE, "fetch", "origin", PIN]
        same(git.calls[2:], [SHOW.split(), THERE.split(), fetched, ADD])
        same(built.calls, BUILT)
        same(checked, [[*CHECKED, "--repository", AT]])

    def test_a_worktree_already_at_the_pin_is_used_again(self) -> None:
        """Nothing is fetched or added; the audit is built (quick when it is fresh)."""
        git = scripted(there=f"{PIN}\n")
        built = dbl.Scripted()
        code, _, _, checked = pinned(git, built)
        same(code, 0)
        same(git.calls[2:], [SHOW.split(), THERE.split()])
        same(built.calls, BUILT)
        same(checked, [[*CHECKED, "--repository", AT]])

    def test_a_directory_at_another_commit_is_refused(self) -> None:
        """The check is not run against templates of another commit."""
        other = "b" * 40
        code, out, written, checked = pinned(scripted(there=f"{other}\n"))
        same((code, checked, written), (1, [], []))
        has(out, "Refused(do=<Action.MERGE_RELOCK")
        has(out, f"{AT} is at {other}, not {PIN}: remove it")

    def test_a_worktree_that_cannot_be_made_is_refused(self) -> None:
        """A pin the clone cannot fetch says what git said, and nothing is checked."""
        cannot = missing("fatal: remote error: not our ref")
        fetch = f"-C {CLONE} fetch origin {PIN}"
        git = scripted(there=missing("fatal: cannot change to"), **{fetch: cannot})
        code, out, written, checked = pinned(git)
        same((code, checked, written), (1, [], []))
        has(out, f"a worktree of {CLONE} at {PIN} could not be made")
        has(out, "not our ref")

    def test_an_audit_that_does_not_build_is_refused(self) -> None:
        """The check is not run where the audit cannot judge a template."""
        broken = outcomes.Failure.of(status=1, message="error: patsopt failed")
        built = dbl.Scripted(answers={" ".join(BUILT[0]): broken})
        code, out, written, checked = pinned(scripted(there=f"{PIN}\n"), built)
        same((code, checked, written), (1, [], []))
        has(out, f"`bats build` of tools/pin-audit in {AT} failed")
        has(out, "patsopt failed")

    def test_a_head_that_pins_no_repository_is_checked_in_the_clone_named(
        self,
    ) -> None:
        """Without a pin there is no commit to judge at, and no worktree is made."""
        git = scripted(show=missing("fatal: path does not exist"))
        built = dbl.Scripted()
        code, _, _, checked = pinned(git, built)
        same(code, 0)
        same((git.calls[3:], built.calls), ([], []))
        same(checked, [[*CHECKED, "--repository", CLONE]])
