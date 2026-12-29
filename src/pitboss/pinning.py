"""The edge of a relock: ``bats pins-check`` in a clone, then GitHub (pitboss#688).

The keyword is relock-checkouts. The check runs in the clone of the PR's repository
that ``pitboss`` runs in, made whole when it is shallow, and looks the pins it reads up
in the clones of the compiler and of the package repository that ``act`` names
with ``--compiler`` and ``--repository``; a relock without them is refused before
anything runs. The compiler's main is fetched before the check, so a pin newer than
that clone's last fetch is found (pitboss#761).

The check judges a workflow the relock wrote from a template of the package
repository by ``tools/pin-audit`` of that repository's checkout, so the checkout it
is given is a worktree of the named clone at the head's ``.github/repository-version``
with the audit built there (pitboss#705); a worktree that cannot be made or an audit
that does not build refuses the relock, never a check that cannot judge a template.
"""

import argparse
import dataclasses
import re
from collections.abc import Callable, Sequence

from . import outcomes, writes
from .kinds import Action as Verb
from .runner import Runner

COMPILER_UNNAMED = "--compiler <dir>, a clone of bats-lang/bats"
REPOSITORY_UNNAMED = "--repository <dir>, a clone of bats-lang/repository-prototype"
# A shallow clone lacks the merge base the check diffs from: the fetch deepens it.
DEEPENING = {"true": ("--unshallow",)}
# The branch of the compiler a relock pins the newest commit of.
COMPILER_BRANCH = "main"
# The file of the head that pins the package repository, and the form of a pin.
PINNED = ".github/repository-version"
PIN = re.compile("[0-9a-f]{40}")
# What builds the audit the check judges a template with, in its package.
AUDIT = "tools/pin-audit"
BUILD = ("build", "--only", "debug", "--only", "native", "--repository")


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Programs:
    """What a relock's check runs.

    Attributes:
        git: runs ``git``.
        bats: runs ``bats``.
        bats_in: runs ``bats`` in a directory, for the build of the audit.
    """

    git: Runner
    bats: Runner
    bats_in: Callable[[str], Runner]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Checkouts:
    """The clones a relock's check runs in and looks its pins up in.

    Attributes:
        repo: the PR's repository, whose clone ``pitboss`` runs in.
        compiler: a clone of bats-lang/bats, ``""`` when it is not named.
        repository: a clone of the package repository, ``""`` when it is not named.
    """

    repo: str
    compiler: str
    repository: str


def named(checkouts: Checkouts) -> Sequence[str]:
    """Say the clones the pins are looked up in, as ``bats pins-check`` takes them.

    Args:
        checkouts: the clones.

    Returns:
        ``--compiler`` and ``--repository`` with their directories.

    Raises:
        outcomes.Refusal: one is not named; it says which, as ``act`` takes it.
    """
    unnamed = [
        said
        for directory, said in (
            (checkouts.compiler, COMPILER_UNNAMED),
            (checkouts.repository, REPOSITORY_UNNAMED),
        )
        if not directory
    ]
    if unnamed:
        raise outcomes.Refusal(
            f"the pins-check looks pins up in clones not named: {'; '.join(unnamed)}"
        )
    return ["--compiler", checkouts.compiler, "--repository", checkouts.repository]


def deepening(git: Runner, repo: str) -> Sequence[str]:
    """Read whether the directory is a clone, and what its fetch needs to be whole.

    Args:
        git: runs ``git`` in the directory ``pitboss`` runs in.
        repo: the PR's repository.

    Returns:
        ``--unshallow`` for a shallow clone, else nothing.

    Raises:
        outcomes.Refusal: the directory is no clone; it says where to run it, and
            what git said.
    """
    try:
        shallow = git(["rev-parse", "--is-shallow-repository"])
    except outcomes.Failure as failure:
        raise outcomes.Refusal(
            f"the pins-check reads the PR's history: run it in a clone of {repo}"
            f" ({failure.message})"
        ) from failure
    return DEEPENING.get(shallow.strip(), ())


def pin_of(git: Runner, head: str) -> str:
    """Read the commit of the package repository the head pins.

    Args:
        git: runs ``git`` in the PR's clone.
        head: the head's sha, fetched.

    Returns:
        The pin, or ``""`` when the head has no file of 40 hex digits there.
    """
    try:
        said = git(["show", f"{head}:{PINNED}"]).strip()
    except outcomes.Failure:
        return ""
    return said if PIN.fullmatch(said) else ""


def commit_of(git: Runner, there: str) -> str:
    """Read the commit a directory is a checkout of.

    Args:
        git: runs ``git``.
        there: the directory.

    Returns:
        Its commit, or ``""`` when it is no checkout (it is not there).
    """
    try:
        return git(["-C", there, "rev-parse", "HEAD"]).strip()
    except outcomes.Failure:
        return ""


def fetched(git: Runner, clone: str, wanted: str) -> None:
    """Fetch what is looked up in a clone ``act`` names.

    Args:
        git: runs ``git``.
        clone: the clone.
        wanted: the branch or the commit.
    """
    git(["-C", clone, "fetch", "origin", wanted])


def made(git: Runner, clone: str, there: str, pin: str) -> None:
    """Make the worktree of the clone at the pin, fetching the pin first.

    Args:
        git: runs ``git``.
        clone: the clone of the package repository ``act`` names.
        there: the worktree.
        pin: the commit.

    Raises:
        outcomes.Refusal: git failed; it says what git said and what to do.
    """
    try:
        fetched(git, clone, pin)
        git(["-C", clone, "worktree", "add", "--detach", there, pin])
    except outcomes.Failure as failure:
        raise outcomes.Refusal(
            f"the pins-check judges templates at {pin}: a worktree of {clone} at"
            f" {pin} could not be made ({failure.message}); fetch {pin} there"
        ) from failure


def worktree_at(git: Runner, clone: str, pin: str) -> str:
    """Find, or make, the worktree of the clone at the pin.

    Args:
        git: runs ``git``.
        clone: the clone of the package repository ``act`` names.
        pin: the commit.

    Returns:
        The worktree, beside the clone.

    Raises:
        outcomes.Refusal: the directory is at another commit; it says to remove it.
    """
    there = f"{clone.rstrip('/')}-at-{pin[:12]}"
    found = commit_of(git, there)
    if found and found != pin:
        raise outcomes.Refusal(
            f"the pins-check judges templates at {pin}, and {there} is at {found},"
            f" not {pin}: remove it"
        )
    if not found:
        made(git, clone, there, pin)
    return there


def judging(programs: Programs, clone: str, head: str) -> str:
    """Give the checkout of the package repository the check judges templates in.

    Args:
        programs: what the check runs.
        clone: the clone ``act`` names.
        head: the head's sha, fetched.

    Returns:
        The worktree at the head's pin with the audit built, or the clone as named
        when the head pins no commit (nothing to judge a template at).

    Raises:
        outcomes.Refusal: the worktree cannot be had, or the audit does not build.
    """
    pin = pin_of(programs.git, head)
    if not pin:
        return clone
    there = worktree_at(programs.git, clone, pin)
    try:
        programs.bats_in(f"{there}/{AUDIT}")([*BUILD, there])
    except outcomes.Failure as failure:
        raise outcomes.Refusal(
            f"the pins-check judges templates with the audit: `bats build` of {AUDIT}"
            f" in {there} failed ({failure.message})"
        ) from failure
    return there


def pins_checked(programs: Programs, checkouts: Checkouts, w: writes.Write) -> None:
    """Fetch a PR's base and head and the compiler, then run ``bats pins-check``.

    The check reads the base as ``origin/<base>`` and the head as its sha, and the
    package repository in the checkout ``judging`` gives; only the exit status of
    each program is read, and of a check that fails, what it printed: its NOT OK
    lines are on standard output (pitboss#709).

    Args:
        programs: what the check runs.
        checkouts: the clones.
        w: the write; ``branch`` is the base, ``number`` the PR, ``head`` its sha.

    Raises:
        outcomes.Unpinning: the pins-check exited non-zero; it carries what it said.
    """
    named(checkouts)
    deeper = deepening(programs.git, checkouts.repo)
    programs.git(["fetch", *deeper, "origin", w.branch, f"pull/{w.number}/head"])
    fetched(programs.git, checkouts.compiler, COMPILER_BRANCH)
    package = judging(programs, checkouts.repository, w.head)
    flags = named(dataclasses.replace(checkouts, repository=package))
    try:
        programs.bats(["pins-check", f"origin/{w.branch}", w.head, *flags])
    except outcomes.Failure as failure:
        said = (failure.printed.strip(), failure.message)
        raise outcomes.Unpinning("\n".join(x for x in said if x)) from failure


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Pinning:
    """The edge of a relock's merge: ``pins-check`` in the checkout, else GitHub."""

    _github: writes.Hub
    _programs: Programs
    _checkouts: Checkouts

    def write(self, w: writes.Write) -> None:
        """Write one action: the pins-check runs here, any other write goes to GitHub.

        Args:
            w: the write.
        """
        {
            Verb.PINS_CHECK: lambda x: pins_checked(self._programs, self._checkouts, x)
        }.get(w.do, self._github.write)(w)


def relocking(
    options: argparse.Namespace, github: writes.Hub, git: Runner
) -> writes.Hub:
    """Make the edge of a relock from the command line.

    Args:
        options: the command line, with its clones and its ``bats``.
        github: the GitHub of the repository.
        git: runs ``git``.

    Returns:
        The edge.
    """
    programs = Programs(git=git, bats=options.bats, bats_in=options.bats_in)
    checkouts = Checkouts(
        repo=options.repo, compiler=options.compiler, repository=options.repository
    )
    return Pinning(_github=github, _programs=programs, _checkouts=checkouts)
