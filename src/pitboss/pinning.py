"""The edge of a relock: ``bats pins-check`` in a clone, then GitHub (pitboss#688).

The keyword is relock-checkouts. The check runs in the clone of the PR's repository
that ``pitboss`` runs in, made whole when it is shallow, and looks the pins it reads up
in the clones of the compiler and of the package repository that ``act`` names
with ``--compiler`` and ``--repository``; a relock without them is refused before
anything runs.
"""

import dataclasses
from collections.abc import Sequence

from . import outcomes, writes
from .kinds import Action as Verb
from .runner import Runner

COMPILER_UNNAMED = "--compiler <dir>, a clone of bats-lang/bats"
REPOSITORY_UNNAMED = "--repository <dir>, a clone of bats-lang/repository-prototype"
# A shallow clone lacks the merge base the check diffs from: the fetch deepens it.
DEEPENING = {"true": ("--unshallow",)}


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


def pins_checked(
    git: Runner, bats: Runner, checkouts: Checkouts, w: writes.Write
) -> None:
    """Fetch a PR's base and head, then run ``bats pins-check`` on them.

    The check reads the base as ``origin/<base>`` and the head as its sha; only
    the exit status of each program is read.

    Args:
        git: runs ``git``.
        bats: runs ``bats``.
        checkouts: the clones.
        w: the write; ``branch`` is the base, ``number`` the PR, ``head`` its sha.

    Raises:
        outcomes.Unpinning: the pins-check exited non-zero; it carries what it said.
    """
    flags = named(checkouts)
    deeper = deepening(git, checkouts.repo)
    git(["fetch", *deeper, "origin", w.branch, f"pull/{w.number}/head"])
    try:
        bats(["pins-check", f"origin/{w.branch}", w.head, *flags])
    except outcomes.Failure as failure:
        raise outcomes.Unpinning(failure.message) from failure


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Pinning:
    """The edge of a relock's merge: ``pins-check`` in the checkout, else GitHub."""

    _github: writes.Hub
    _git: Runner
    _bats: Runner
    _checkouts: Checkouts

    def write(self, w: writes.Write) -> None:
        """Write one action: the pins-check runs here, any other write goes to GitHub.

        Args:
            w: the write.
        """
        {
            Verb.PINS_CHECK: lambda x: pins_checked(
                self._git, self._bats, self._checkouts, x
            )
        }.get(w.do, self._github.write)(w)
