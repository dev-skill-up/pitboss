"""The commands ``check-ready`` and ``recheck-ready`` (keyword: check-ready).

``check-ready`` is the check a repository requires so that a PR that is not
plan-checked, reviewed and approved cannot merge, by hand, by auto-merge or by the
merge queue. It reads the PR with its CI and base not looked at (``sights.py``) and
exits 0 only when the state may merge (``machine.MERGE_READY``).

``recheck-ready`` runs that check again once the plan check is posted: GitHub runs
a check again only on a push or by hand.
"""

import argparse
import functools
import sys
from collections.abc import Callable, Mapping

from . import (
    any_state,
    census,
    hub,
    learn,
    machine,
    outcomes,
    pulls,
    rechecks,
    vouching,
)
from . import writes
from . import facet_types as fc
from . import recheck_states as rs
from .kinds import Action as Verb
from .kinds import Unparseable, described
from .seen import Gates, Texts

Read = Callable[[Texts, str, int, Gates], any_state.State]


def check_ready_command(
    read: Read, options: argparse.Namespace, call: hub.Runner, git: hub.Runner
) -> int:
    """Print a PR's state as its CI reads it, and whether it may merge.

    The association and the access each comment's trust is read from go to
    standard error first, so the job's log says why a form counted or not
    (keyword: trust).

    Args:
        read: reads what was fetched of a PR into its state (the parser).
        options: the command line; ``pr`` is the PR's number, read from a merge
            queue's branch when the check runs for one.
        call: runs ``gh``.
        git: unused.

    Returns:
        0 when the state may merge, else 1.
    """
    texts = hub.fetch(call, options.repo, options.pr)
    for line in vouching.trust_log(
        texts.commented.comments, texts.commented.permissions
    ):
        print(line, file=sys.stderr)
    state = read(texts, options.repo, options.pr, Gates(sight=fc.Sight.WITHOUT_CI))
    print(census.line(options.repo, state))
    return int(not machine.merge_ready(state))


Act = Callable[[rs.Recheck, int, writes.Hub], outcomes.Outcome]
Command = Callable[[argparse.Namespace, hub.Runner, hub.Runner], int]


def rerun(state: rs.Recheck, number: int, hub: writes.Hub) -> outcomes.Outcome:
    """Run the job again.

    Args:
        state: the job; the machine gives a finished one.
        number: the PR.
        hub: the edge that writes.

    Returns:
        ``Done``.
    """
    rerun_of = writes.Write(do=Verb.RERUN_JOB, number=number, job=state.id)
    return writes.written(hub, rerun_of)


def report(state: rs.Recheck, number: int, hub: writes.Hub) -> outcomes.Outcome:
    """Say why the job is not run again.

    Args:
        state: the job.
        number: unused.
        hub: unused.

    Returns:
        The report.
    """
    return outcomes.Reported(brief=f"{state.tag.name}: {state.job}")


DO: Mapping[Verb, Act] = {Verb.RERUN_JOB: rerun, Verb.REPORT: report}


def recheck_ready_command(
    options: argparse.Namespace, call: hub.Runner, git: hub.Runner
) -> int:
    """Run a job of a PR's head again, unless its workflow run is not done.

    Args:
        options: the command line; ``job`` names the job.
        call: runs ``gh``.
        git: unused.

    Returns:
        1 when an input cannot be read or the rerun failed, else 0.
    """
    repo, number = options.repo, options.number
    head = pulls.head_of(hub.get(call, f"repos/{repo}/pulls/{number}"))
    checks = learn.checked(call, repo, head)[0]
    state = rechecks.recheck(checks, options.job, number)
    if isinstance(state, Unparseable):
        print(f"{repo}#{number}: {described(state)}")
        return 1
    rule = machine.next_rule(state)
    edge = hub.Github(_run=call, _repo=repo)
    outcome = outcomes.settled(rule.do, lambda: DO[rule.do](state, number, edge))
    print(f"{repo}#{number}: {state.tag.name} -> {rule.do.name}: {outcome}")
    return int(isinstance(outcome, outcomes.Failed))


def commands(read: Read) -> Mapping[str, Command]:
    """Name the commands of this module, with the parser ``check-ready`` reads by.

    Args:
        read: reads a PR into its state.

    Returns:
        Each command by its word.
    """
    return {
        "check-ready": functools.partial(check_ready_command, read),
        "recheck-ready": recheck_ready_command,
    }
