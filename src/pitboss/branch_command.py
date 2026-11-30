"""The command ``stale-branches`` (keyword: stale-branches)."""

import argparse
import sys
from collections.abc import Sequence

from . import branches, hub, machine, outcomes, sweeping, writes
from .branch_states import Branch
from .kinds import Unparseable, described

EDGES = {True: hub.Github, False: hub.Dry}
PAST = {True: "deleted", False: "would delete"}


def read(call: hub.Runner, repo: str) -> Sequence[Branch] | Unparseable:
    """Read the branches of a repository into their states.

    Args:
        call: runs ``gh``.
        repo: ``owner/name``.

    Returns:
        A state for each branch, or the ``Unparseable`` that names the input.
    """
    return branches.states(
        hub.at(call, "repos", repo, "branches"),
        hub.at(call, "repos", repo, "pulls?state=all"),
        hub.get(call, f"repos/{repo}"),
        repo,
    )


def stale_branches_command(
    options: argparse.Namespace, call: hub.Runner, git: hub.Runner
) -> int:
    """List the remote branches whose PRs are all merged or closed, or delete them.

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
    done = [(x, sweeping.run(machine.next_rule(x).do, x, edge)) for x in found]
    past = PAST[options.no_dry_run]
    print("\n".join(sweeping.said(o, x.name, past) for x, o in done))
    lost = [o for _, o in done if isinstance(o, outcomes.NotLanded)]
    if lost:
        print(f"NOT LANDED: {lost[0]}", file=sys.stderr)
        return lost[0].exit
    return int(any(isinstance(o, outcomes.Failed) for _, o in done))
