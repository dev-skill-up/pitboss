"""The commands ``check-ready`` and ``recheck-ready`` (keyword: check-ready).

``check-ready`` is the check a repository requires so that a PR that is not
plan-checked, reviewed and approved cannot merge, by hand, by auto-merge or by the
merge queue. It reads the PR as ``act`` reads it, one parse (keyword: one-parse),
prints the state ``act`` runs, and exits 0 only when the state read with the facets
that are not the PR's own set aside may merge (``verdicts.py``).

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
    approvals,
    asks,
    briefs,
    census,
    ended,
    hub,
    learn,
    machine,
    outcomes,
    pending,
    pulls,
    rechecks,
    vouching,
)
from . import writes
from . import recheck_states as rs
from .kinds import Action as Verb, Do
from .runner import Command
from .kinds import Unparseable
from .refusal import described
from .seen import Gates, Texts

Read = Callable[[Texts, str, int, Gates], any_state.Parsed]
GatesOf = Callable[[argparse.Namespace, hub.Runner, str], Gates]
Asked = Callable[[argparse.Namespace], asks.Ask]
Run = Callable[[Do, any_state.State, asks.Ask, writes.Hub], outcomes.Outcome]
END = "---- end of comment ----"


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Reader:
    """How ``check-ready`` and ``review-form`` read a PR: as ``act`` reads it.

    Attributes:
        read: reads what was fetched of a PR (the parser).
        gated: reads the gates of a repository's runners and the hold
            (``pressing.gates_of``).
    """

    read: Read
    gated: GatesOf


def read_as_act(
    by: Reader, options: argparse.Namespace, call: hub.Runner, number: int
) -> any_state.Parsed:
    """Read a PR as ``act`` reads it: under the gates of its runners and hold.

    The association and the access each comment's trust is read from go to
    standard error first, so the job's log says why a form counted or not
    (keyword: trust).

    Args:
        by: how it is read.
        options: the command line.
        call: runs ``gh``.
        number: the PR.

    Returns:
        Its state, and whether it may merge.
    """
    gates = by.gated(options, call, options.repo)
    texts = hub.fetch(call, options.repo, number)
    for line in [
        *vouching.trust_log(texts.commented.comments, texts.commented.permissions),
        *ended.unread_files(texts.failed.notes),
    ]:
        print(line, file=sys.stderr)
    return by.read(texts, options.repo, number, gates)


def check_ready_command(
    by: Reader, options: argparse.Namespace, call: hub.Runner, git: hub.Runner
) -> int:
    """Print a PR's state as ``act`` reads it, its brief, and whether it may merge.

    Args:
        by: how it is read.
        options: the command line; ``pr`` is the PR's number, read from a merge
            queue's branch when the check runs for one.
        call: runs ``gh``.
        git: unused.

    Returns:
        0 when the PR may merge, else 1.
    """
    found = read_as_act(by, options, call, options.pr)
    print(census.line(options.repo, found.state), briefs.brief(found.state), sep=": ")
    return int(not found.ready)


Act = Callable[[rs.Recheck, int, writes.Hub], outcomes.Outcome]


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


ACTIONS: Mapping[Verb, Act] = {Verb.RERUN_JOB: rerun}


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
    outcome = pending.run(
        rule.do,
        lambda v: outcomes.settled(v, lambda: ACTIONS[v](state, number, edge)),
        lambda: f"{state.tag.name}: {state.job}",
    )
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
        reader: how it reads a PR.
        asked: reads the grades and grounds from the command line.
    """

    run: Run
    reader: Reader
    asked: Asked


def not_due(
    do: Do, state: any_state.State, ask: asks.Ask, edge: writes.Hub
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
    state = read_as_act(by.reader, options, call, options.number).state
    step = machine.next_rule(state).do
    reviews: dict[Do, Run] = {verb: by.run for verb in approvals.APPROVES}
    act = reviews.get(step, not_due)
    outcome = act(step, state, by.asked(options), Printing(_out=sys.stdout))
    print(f"{census.line(options.repo, state)}: {outcome}", file=sys.stderr)
    return int(isinstance(outcome, outcomes.Refused | outcomes.Failed))


def commands(reader: Reader, asked: Asked, run: Run) -> Mapping[str, Command]:
    """Name the commands of this module, with what they read and run by.

    Args:
        reader: how a PR is read.
        asked: reads the grades and grounds from the command line.
        run: runs the action the machine names.

    Returns:
        Each command by its word.
    """
    return {
        "check-ready": functools.partial(check_ready_command, reader),
        "recheck-ready": recheck_ready_command,
        "review-form": functools.partial(
            review_form_command, Reviewing(run=run, reader=reader, asked=asked)
        ),
    }
