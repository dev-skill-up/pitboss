"""The command ``stale-branches`` (keyword: stale-branches)."""

import argparse
from collections.abc import Sequence

from . import branches, hub, machine, outcomes, sweeping, writes
from .branch_states import BranchKept, Judged
from .kinds import Unparseable
from .refusal import described

EDGES = {True: hub.Github, False: hub.Dry}
PAST = {True: "deleted", False: "would delete"}


def read(call: hub.Runner, repo: str) -> Sequence[Judged] | Unparseable:
    """Read the branches of a repository and judge each: stale or kept.

    Args:
        call: runs ``gh``.
        repo: ``owner/name``.

    Returns:
        Each branch, stale or kept, or the ``Unparseable`` that names the input.
    """
    return branches.states(
        hub.at(call, "repos", repo, "branches"),
        hub.at(call, "repos", repo, "pulls?state=all"),
        hub.get(call, f"repos/{repo}"),
        repo,
    )


def disposed(state: Judged, edge: writes.Hub, past: str) -> tuple[str, bool]:
    """Say a kept branch, or run the machine's action on a stale one and say it.

    Args:
        state: the branch.
        edge: the edge that writes.
        past: ``deleted`` for a run, ``would delete`` for a dry run.

    Returns:
        Its line, and whether its delete failed.
    """
    if isinstance(state, BranchKept):
        return branches.said_kept(state), False
    outcome = sweeping.run(machine.next_rule(state).do, state, edge)
    failed = isinstance(outcome, outcomes.Failed)
    return sweeping.said(outcome, state.name, past), failed


def stale_branches_command(
    options: argparse.Namespace, call: hub.Runner, git: hub.Runner
) -> int:
    """Say each remote branch: kept and why, or stale and deleted (or would be).

    Args:
        options: the command line; the branches are deleted only with
            ``--no-dry-run``.
        call: runs ``gh``.
        git: unused.

    Returns:
        1 when an input cannot be read or a delete failed, else 0.
    """
    found = read(call, options.repo)
    if isinstance(found, Unparseable):
        print(f"{options.repo}: {described(found)}")
        return 1
    edge: writes.Hub = EDGES[options.no_dry_run](_repo=options.repo, _run=call)
    done = [disposed(x, edge, PAST[options.no_dry_run]) for x in found]
    print("\n".join(line for line, _ in done))
    return int(any(failed for _, failed in done))
