"""Remote branches: the parser reads each into one state (keyword: stale-branches)."""

from collections.abc import Mapping, Sequence

from . import kinds
from .branch_states import BranchKept, BranchStale, Judged, Why
from .bad import Bad, Fields
from .fields import one_of, text_of, truth, whole
from .kinds import Source
from .reading import joined, object_of, one
from .refusal import unparseable

Pulls = Mapping[str, Mapping[int, bool]]
STATES = {"open", "closed"}


def pulls_of(text: str, repo: str) -> Pulls:
    """Read the PRs of a repository by the branch they come from.

    Args:
        text: the answer of ``pulls?state=all``.
        repo: ``owner/name``; a PR from a fork is of the fork's branch, not of ours.

    Returns:
        For each branch, each PR number and whether it is open.

    """
    found: dict[str, dict[int, bool]] = {}
    for row in joined(Source.LIST, text):
        head = object_of(Source.PULL, "head", row.get("head"))
        origin = head.get("repo")
        if isinstance(origin, dict) and origin.get("full_name") == repo:
            state = one_of(
                Source.PULL, "state", text_of(Source.PULL, row, "state"), STATES
            )
            found.setdefault(text_of(Source.PULL, head, "ref"), {})[
                whole(Source.PULL, row, "number")
            ] = (state == "open")
    return found


def why_kept(
    name: str, default: str, row: Fields, own: Mapping[int, bool]
) -> Sequence[Why]:
    """Name the reasons a branch is not deleted.

    Args:
        name: the branch.
        default: the repository's default branch.
        row: the branch as GitHub lists it.
        own: its PRs, and whether each is open.

    Returns:
        The reasons, the first being the one said; none when it is stale.
    """
    reasons = {
        Why.DEFAULT: name == default,
        Why.PROTECTED: truth(Source.BRANCHES, row, "protected"),
        Why.OPEN_PR: any(own.values()),
        Why.NO_PR: not own,
    }
    return [why for why, holds in reasons.items() if holds]


def judge(row: Fields, default: str, pulls: Pulls) -> Judged:
    """Say whether one branch is stale or kept, and why it is kept.

    Args:
        row: the branch.
        default: the repository's default branch.
        pulls: each branch's PRs.

    Returns:
        The branch as ``BranchStale``, or as ``BranchKept`` with its reason.
    """
    name = text_of(Source.BRANCHES, row, "name")
    own = pulls.get(name, {})
    kept = why_kept(name, default, row, own)
    if kept:
        return BranchKept(name=name, why=kept[0])
    newest = max(own)
    note = f"its newest PR #{newest} is merged or closed"
    return BranchStale(name=name, pull=newest, note=note)


def states(
    branches: str, pulls: str, repository: str, repo: str
) -> Sequence[Judged] | kinds.Unparseable:
    """Read every remote branch of a repository and judge it: stale or kept.

    Args:
        branches: the answer of ``branches``.
        pulls: the answer of ``pulls?state=all``.
        repository: the answer of the repository.
        repo: ``owner/name``.

    Returns:
        Each branch, stale or kept, in the order GitHub lists them, or the
        ``Unparseable`` that names the input.
    """
    try:
        default = text_of(Source.REPOS, one(Source.REPOS, repository), "default_branch")
        found = pulls_of(pulls, repo)
        return [judge(r, default, found) for r in joined(Source.BRANCHES, branches)]
    except Bad as bad:
        return unparseable(bad, 0)


def brief(state: BranchStale) -> str:
    """Say what is done with a branch.

    Args:
        state: the state.

    Returns:
        One line.
    """
    return (
        f"{state.name}: {state.tag.name.removeprefix('BRANCH_').lower()}, {state.note}"
    )


def said_kept(state: BranchKept) -> str:
    """Say a branch that is kept.

    Args:
        state: the branch.

    Returns:
        One line: the branch and why it is kept.
    """
    return f"{state.name}: kept, {state.why.value}"
