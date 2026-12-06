"""The commands ``check-ready`` and ``recheck-ready`` (keyword: check-ready).

``check-ready`` is the check a repository requires so that a PR that is not
plan-checked, reviewed and approved cannot merge, by hand, by auto-merge or by the
merge queue. It reads the PR with its CI and base not looked at (``sights.py``) and
exits 0 only when the state may merge (``machine.MERGE_READY``).

``recheck-ready`` runs that check again once the plan check is posted: GitHub runs
a check again only on a push or by hand.

``review-form`` (keyword: review-form, pitboss#588) prints the review comments a
reviewer posts on the head of a PR read the same way, in the forms the parser reads
(``composed.each_form``), so no document outside pitboss holds a copy of the form.
It runs the review the machine names through an edge that prints instead of
posting, and posts nothing.
"""

import argparse
import dataclasses
import functools
import sys
from collections.abc import Callable, Mapping
from typing import TextIO

from . import (
    any_state,
    asks,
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
Asked = Callable[[argparse.Namespace], asks.Ask]
Run = Callable[[Verb, any_state.State, asks.Ask, writes.Hub], outcomes.Outcome]
END = "---- end of comment ----"


def without_ci(
    read: Read, options: argparse.Namespace, call: hub.Runner, number: int
) -> any_state.State:
    """Read a PR as its CI reads it: its own checks and base not looked at.

    The association and the access each comment's trust is read from go to
    standard error first, so the job's log says why a form counted or not
    (keyword: trust).

    Args:
        read: reads what was fetched of a PR into its state (the parser).
        options: the command line.
        call: runs ``gh``.
        number: the PR.

    Returns:
        Its state.
    """
    texts = hub.fetch(call, options.repo, number)
    for line in vouching.trust_log(
        texts.commented.comments, texts.commented.permissions
    ):
        print(line, file=sys.stderr)
    return read(texts, options.repo, number, Gates(sight=fc.Sight.WITHOUT_CI))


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
    state = without_ci(read, options, call, options.pr)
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


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Printing:
    """An edge that prints each comment to the stream it holds instead of posting."""

    _out: TextIO

    def write(self, w: writes.Write) -> None:
        """Print one comment, and the line that ends it.

        Args:
            w: the write.
        """
        print(w.text, END, sep="\n", file=self._out)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Reviewing:
    """What ``review-form`` reads and runs by.

    Attributes:
        run: runs the action the machine names (``dispatch.run``).
        read: reads a PR into its state (the parser).
        asked: reads the grades and grounds from the command line.
    """

    run: Run
    read: Read
    asked: Asked


def not_due(
    do: Verb, state: any_state.State, ask: asks.Ask, edge: writes.Hub
) -> outcomes.Outcome:
    """Say that the machine names no review for the state.

    Args:
        do: the action the machine names.
        state: unused.
        ask: unused.
        edge: unused.

    Returns:
        ``Refused``.
    """
    return outcomes.Refused(do=do, why="no review is due")


def review_form_command(
    by: Reviewing,
    options: argparse.Namespace,
    call: hub.Runner,
    git: hub.Runner,
) -> int:
    """Print the review comments of a PR's head, with the grades and grounds given.

    Args:
        by: what it reads and runs by.
        options: the command line.
        call: runs ``gh``.
        git: unused.

    Returns:
        1 when no review is due or what was given does not make one, else 0.
    """
    state = without_ci(by.read, options, call, options.number)
    step = machine.next_rule(state).do
    act = {Verb.REVIEW: by.run, Verb.REVIEW_PLAN: by.run}.get(step, not_due)
    outcome = act(step, state, by.asked(options), Printing(_out=sys.stdout))
    print(f"{census.line(options.repo, state)}: {outcome}", file=sys.stderr)
    return int(isinstance(outcome, outcomes.Refused | outcomes.Failed))


def commands(read: Read, asked: Asked, run: Run) -> Mapping[str, Command]:
    """Name the commands of this module, with what they read and run by.

    Args:
        read: reads a PR into its state.
        asked: reads the grades and grounds from the command line.
        run: runs the action the machine names.

    Returns:
        Each command by its word.
    """
    return {
        "check-ready": functools.partial(check_ready_command, read),
        "recheck-ready": recheck_ready_command,
        "review-form": functools.partial(
            review_form_command, Reviewing(run=run, read=read, asked=asked)
        ),
    }
