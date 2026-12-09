"""The edge's reads of what a PR's base branch says of it (keyword: merge-queue-entry).

GitHub answers ``auto_merge`` null for a PR the merge queue took at once, so the
queue's own branch of the PR, ``gh-readonly-queue/<base>/pr-<number>-<sha>``, is
read beside the rules of the base.
"""

from .pulls import Base, base_of
from .runner import Runner, get


def read(run: Runner, repo: str, number: int, pull: str) -> Base:
    """Read the rules of a PR's base branch and the PR's merge queue branches.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        number: the PR.
        pull: its answer, which names its base branch.

    Returns:
        The answers, empty lists when the answer names no branch.
    """
    branch = base_of(pull)
    if not branch:
        return Base()
    root = f"repos/{repo}"
    return Base(
        rules=get(run, f"{root}/rules/branches/{branch}"),
        queue=get(
            run, f"{root}/git/matching-refs/heads/{queue_prefix(branch, number)}"
        ),
    )


def queue_prefix(branch: str, number: int) -> str:
    """Name the start of every merge queue branch of a PR.

    Args:
        branch: its base branch.
        number: the PR.

    Returns:
        ``gh-readonly-queue/<base>/pr-<number>-``; the dash keeps PR 13 from
        matching the branches of PR 134.
    """
    return f"gh-readonly-queue/{branch}/pr-{number}-"
