"""Remote branches: the parser reads each into one state (keyword: stale-branches)."""

from collections.abc import Mapping, Sequence

from . import kinds
from .branch_states import BranchStale, Why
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


def why_kept(protected: bool, own: Mapping[int, bool]) -> Sequence[Why]:
    """Name the reasons a branch is not deleted.

    Args:
        protected: it is the default branch or protected.
        own: its PRs, and whether each is open.

    Returns:
        The reasons, the first being the one said; none when it is stale.
    """
    reasons = {
        Why.PROTECTED: protected,
        Why.OPEN_PR: any(own.values()),
        Why.NO_PR: not own,
    }
    return [why for why, holds in reasons.items() if holds]


def stale(row: Fields, default: str, pulls: Pulls) -> Sequence[BranchStale]:
    """Say whether one branch is stale: kept branches are no work item.

    Args:
        row: the branch.
        default: the repository's default branch.
        pulls: each branch's PRs.

    Returns:
        The branch as ``BranchStale``, none when it is kept.
    """
    name = text_of(Source.BRANCHES, row, "name")
    own = pulls.get(name, {})
    protected = name == default or truth(Source.BRANCHES, row, "protected")
    if why_kept(protected, own):
        return []
    newest = max(own)
    note = f"its newest PR #{newest} is merged or closed"
    return [BranchStale(name=name, pull=newest, note=note)]


def states(
    branches: str, pulls: str, repository: str, repo: str
) -> Sequence[BranchStale] | kinds.Unparseable:
    """Read every remote branch of a repository into its state.

    Args:
        branches: the answer of ``branches``.
        pulls: the answer of ``pulls?state=all``.
        repository: the answer of the repository.
        repo: ``owner/name``.

    Returns:
        A state for each branch, or the ``Unparseable`` that names the input.
    """
    try:
        default = text_of(Source.REPOS, one(Source.REPOS, repository), "default_branch")
        found = pulls_of(pulls, repo)
        return [
            x
            for r in joined(Source.BRANCHES, branches)
            for x in stale(r, default, found)
        ]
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
