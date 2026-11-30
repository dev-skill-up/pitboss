"""The command line: each command and what it is given."""

import argparse
from collections.abc import Iterable

from . import kinds, tickets

GRADES = {
    "approved": kinds.Grade.APPROVED,
    "changes-needed": kinds.Grade.CHANGES_NEEDED,
}
VERDICTS = {"ok": kinds.Verdict.OK, "refused": kinds.Verdict.REFUSED}
RULINGS = {"steps": kinds.Ruling.STEPS, "escalate": kinds.Ruling.ESCALATE}


def add_filing(sub: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    """Add ``file-ticket``, whose arguments are the parts of a ticket.

    Args:
        sub: the commands.
    """
    one = sub.add_parser("file-ticket")
    one.add_argument("repo")
    one.add_argument("--title", required=True)
    one.add_argument("--priority", choices=sorted(tickets.PRIORITIES), required=True)
    one.add_argument("--body", default="")
    one.add_argument(
        "--done-when",
        nargs=2,
        action="append",
        default=[],
        metavar=("CLAIM", "COMMAND"),
    )


def add_options(one: argparse.ArgumentParser) -> None:
    """Add what a command may be given besides the repository and the number.

    Args:
        one: the command.
    """
    one.add_argument("--hold", action="store_true")
    one.add_argument("--pressure", action="store_true")
    one.add_argument("--text", default="")
    one.add_argument("--branch", default="")
    one.add_argument("--verdict", choices=VERDICTS, default="ok")
    one.add_argument("--ruling", choices=RULINGS, default="steps")
    one.add_argument("--plan", choices=GRADES, default="approved")
    one.add_argument("--execution", choices=GRADES, action="append", default=[])
    one.add_argument("--on", action="append", default=[])
    one.add_argument("--overlap-check", default="")
    one.add_argument("--quarantine-check", default="")
    one.add_argument("--race-check", default="")


def command_line(repo_words: Iterable[str]) -> argparse.ArgumentParser:
    """Build the command line.

    Args:
        repo_words: the commands that take a repository.

    Returns:
        The parser.
    """
    top = argparse.ArgumentParser(prog="pitboss")
    sub = top.add_subparsers(dest="command", required=True)
    sub.add_parser("expand").add_argument("template")
    add_filing(sub)
    every = sub.add_parser("census")
    every.add_argument("owner")
    every.add_argument("--repo", action="append", default=[])
    for word in set(repo_words) - {"file-ticket"}:
        one = sub.add_parser(word)
        one.add_argument("repo")
        one.add_argument("number", type=int, nargs="?", default=0)
        add_options(one)
    return top
