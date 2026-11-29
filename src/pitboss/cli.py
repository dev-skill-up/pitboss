"""Commands: ``next``, ``act`` (a PR), ``act-ticket`` and ``file-ticket``."""

import argparse
import sys
from collections.abc import Sequence

from . import actions, briefs, hub, machine, parse, tickets
from . import states as s

GRADES = {"approved": s.Grade.APPROVED, "changes-needed": s.Grade.CHANGES_NEEDED}
VERDICTS = {"ok": s.Verdict.OK, "refused": s.Verdict.REFUSED}


def read_pull(
    run: hub.Runner, repo: str, number: int, gates: parse.Gates
) -> s.PullState | s.Unparseable:
    """Read one PR into its state.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        number: the PR.
        gates: holds and pressure.

    Returns:
        Its state.
    """
    return parse.pull(hub.fetch(run, repo, number), repo, number, gates)


def read_pulls(
    run: hub.Runner, repo: str, gates: parse.Gates
) -> Sequence[s.PullState | s.Unparseable]:
    """Read every open PR into its state.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        gates: holds and pressure.

    Returns:
        Their states.
    """
    found = parse.open_numbers(hub.get(run, f"repos/{repo}/pulls?state=open"))
    return (
        [found]
        if isinstance(found, s.Unparseable)
        else [read_pull(run, repo, n, gates) for n in found]
    )


def listing(run: hub.Runner, repo: str, gates: parse.Gates) -> Sequence[s.State]:
    """Read every open PR and ticket into its state.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        gates: holds and pressure.

    Returns:
        Their states.
    """
    pulls = read_pulls(run, repo, gates)
    text = hub.get(run, f"repos/{repo}/issues?state=open")
    return [*pulls, *tickets.ticket_states(text, repo, pulls)]


def read_ticket(run: hub.Runner, repo: str, number: int, gates: parse.Gates) -> s.State:
    """Read one ticket into its state.

    Args:
        run: runs ``gh``.
        repo: ``owner/name``.
        number: the ticket.
        gates: holds and pressure.

    Returns:
        Its state.
    """
    text = hub.get(run, f"repos/{repo}/issues/{number}")
    return tickets.issue(text, repo, number, read_pulls(run, repo, gates))


READS = {"act": read_pull, "act-ticket": read_ticket}


def number_of(state: s.State) -> int:
    """Say which PR or ticket a state is of.

    Args:
        state: the state.

    Returns:
        Its number.
    """
    match state:
        case (
            s.TicketClosed(number=n)
            | s.TicketNeedsPr(number=n)
            | s.TicketHasPr(number=n)
        ):
            return n
        case s.Unparseable(number=n):
            return n
        case _:
            return state.pr.number


def lines(found: Sequence[s.State], number: int) -> str:
    """Say each state's next action and brief, or those of one number.

    Args:
        found: the states.
        number: the item, 0 for all.

    Returns:
        One line for each.
    """
    return "\n".join(
        f"{machine.next_rule(x).do.name}: {briefs.brief(x)}"
        for x in found
        if not number or number_of(x) == number
    )


def command_line() -> argparse.ArgumentParser:
    """Build the command line.

    Returns:
        The parser.
    """
    top = argparse.ArgumentParser(prog="pitboss")
    sub = top.add_subparsers(dest="command", required=True)
    for word in ("next", "act", "act-ticket", "file-ticket"):
        one = sub.add_parser(word)
        one.add_argument("repo")
        one.add_argument("number", type=int, nargs="?", default=0)
        one.add_argument("--hold", action="store_true")
        one.add_argument("--pressure", action="store_true")
        one.add_argument("--text", default="")
        one.add_argument("--branch", default="")
        one.add_argument("--verdict", choices=VERDICTS, default="ok")
        one.add_argument("--plan", choices=GRADES, default="approved")
        one.add_argument("--execution", choices=GRADES, action="append", default=[])
    return top


def main(
    argv: Sequence[str] | None = None,
    call: hub.Runner = hub.call_gh,
    git: hub.Runner = hub.call_git,
) -> int:
    """Run a command.

    Args:
        argv: the arguments, ``sys.argv`` by default.
        call: runs ``gh``.
        git: runs ``git``.

    Returns:
        The exit status.
    """
    o = command_line().parse_args(argv)
    gates = parse.Gates(hold=o.hold, pressure=o.pressure)
    ask = actions.Ask(
        text=o.text,
        verdict=VERDICTS[o.verdict],
        plan=GRADES[o.plan],
        execution=[GRADES[g] for g in o.execution],
        branch=o.branch,
    )
    github = hub.Github(_repo=o.repo, _run=call)
    if o.command == "next":
        print(lines(listing(call, o.repo, gates), o.number))
        return 0
    if o.command == "file-ticket":
        print(actions.file_ticket(ask, github))
        return 0
    state = READS[o.command](call, o.repo, o.number, gates)
    do = machine.next_rule(state).do
    edge = {s.Action.PUSH: hub.Git(_run=git)}.get(do, github)
    print(actions.run(do, state, ask, edge))
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
