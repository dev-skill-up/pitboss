"""The command line: each command and what it is given."""

import argparse
import re
from collections.abc import Iterable

from . import asks, kinds, tickets

GRADES = {
    "approved": kinds.Grade.APPROVED,
    "changes-needed": kinds.Grade.CHANGES_NEEDED,
}
VERDICTS = {"ok": asks.Verdict.OK, "refused": asks.Verdict.REFUSED}
RULINGS = {"steps": asks.Ruling.STEPS, "escalate": asks.Ruling.ESCALATE}


UVX = "uvx --from git+https://github.com/dev-skill-up/pitboss pitboss"
STALE_EPILOG = f"""A branch is deleted only when every PR from it is merged or closed.
The default branch, a protected branch, a branch with an open PR and a branch no PR
was opened from are kept and said so. Without --no-dry-run nothing is deleted.

Dry run:  {UVX} stale-branches OWNER/NAME
Delete:   {UVX} stale-branches OWNER/NAME --no-dry-run
"""


CLEAN_EPILOG = f"""Everything in DIRECTORY is removed, with the files it holds: a
clone, a linked worktree, an orphan and a plain directory, whatever its
branch, its changes or its PRs. Four things keep an entry and are said: it
is a symbolic link; a process has its working directory in it (read from
/proc); the file given as --keep-env-file names a path that is it or is
in it (every absolute path in the values of its KEY=VALUE lines, each entry
of a PATH included); or its .git/worktrees/ records a linked worktree that
is kept, which would be left with a dead gitdir. No value of that file is
printed.
OWNER/NAME is not read; it stays for the callers that pass it.
Without --no-dry-run nothing is removed.

Dry run:  {UVX} clean-worktrees OWNER/NAME DIRECTORY --keep-env-file FILE
Remove:   {UVX} clean-worktrees OWNER/NAME DIRECTORY --keep-env-file FILE --no-dry-run
"""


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
    one.add_argument("--dry-run", action="store_true")
    one.add_argument(
        "--done-when",
        nargs=2,
        action="append",
        default=[],
        metavar=("CLAIM", "COMMAND"),
    )


def add_hold(one: argparse.ArgumentParser) -> None:
    """Add ``--hold``, which ``pressing.read`` gives the gates, to a command.

    Args:
        one: the command.
    """
    one.add_argument("--hold", action="store_true")


def add_options(one: argparse.ArgumentParser) -> None:
    """Add what a command may be given besides the repository and the number.

    Args:
        one: the command.
    """
    add_hold(one)
    one.add_argument("--text", default="")
    one.add_argument("--branch", default="")
    # Keyword: relock-checkouts: the clones a relock's pins-check names (pitboss#688).
    one.add_argument("--compiler", default="")
    one.add_argument("--repository", default="")
    one.add_argument("--verdict", choices=VERDICTS)
    one.add_argument("--ruling", choices=RULINGS)
    one.add_argument("--plan", choices=GRADES)
    one.add_argument("--execution", choices=GRADES, action="append", default=[])
    one.add_argument("--on", action="append", default=[])
    one.add_argument("--overlap-check", default="")
    one.add_argument("--quarantine-check", default="")
    one.add_argument("--race-check", default="")


def add_stale_branches(
    sub: "argparse._SubParsersAction[argparse.ArgumentParser]",
) -> None:
    """Add ``stale-branches``: a dry run unless ``--no-dry-run`` is given.

    Args:
        sub: the commands.
    """
    one = sub.add_parser(
        "stale-branches",
        help="list or delete the remote branches whose PRs are all merged or closed",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=STALE_EPILOG,
    )
    one.add_argument("repo")
    one.add_argument("--no-dry-run", action="store_true")


def add_clean_worktrees(
    sub: "argparse._SubParsersAction[argparse.ArgumentParser]",
) -> None:
    """Add ``clean-worktrees``: a dry run unless ``--no-dry-run`` is given.

    Args:
        sub: the commands.
    """
    one = sub.add_parser(
        "clean-worktrees",
        help="list or remove everything in a directory but what is in use or named",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=CLEAN_EPILOG,
    )
    one.add_argument("repo")
    one.add_argument("directory")
    one.add_argument("--no-dry-run", action="store_true")
    add_keep_env_file(one)
    add_act_worktree(sub)


def add_following(
    sub: "argparse._SubParsersAction[argparse.ArgumentParser]",
) -> None:
    """Add ``next``: the repositories, and the directory of worktrees it also reads.

    Args:
        sub: the commands.
    """
    following = sub.add_parser("next")
    following.add_argument("--repo", action="append", required=True)
    following.add_argument("--worktrees")
    following.add_argument("--slots", default="", metavar="LEDGER", help=SLOTS_HELP)
    add_keep_env_file(following)
    add_hold(following)


# keyword: idle-slot (pitboss#712): the ledger ``next --slots`` and ``act-slot`` read.
SLOTS_HELP = (
    "the ledger of the worker slots, a row each: SLOT AGENT TASK SINCE WORKTREE, "
    "tab-separated; AGENT is - once the worker handed back, SINCE is when the row "
    "was set (ISO 8601 with a zone). A slot with no agent and no process in its "
    "worktree, free for more than 10 minutes while work is ready, is said first"
)


def add_act_slot(sub: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    """Add ``act-slot``: an idle slot takes an item, and the ledger says so.

    Args:
        sub: the commands.
    """
    one = sub.add_parser(
        "act-slot", help="give an idle worker slot an item, as ``next`` says"
    )
    one.add_argument("ledger", help=SLOTS_HELP)
    one.add_argument("slot")
    one.add_argument("agent")
    one.add_argument("task", metavar="OWNER/NAME#NUMBER")
    one.add_argument("--worktree", default="-", metavar="DIRECTORY")


def add_act_worktree(
    sub: "argparse._SubParsersAction[argparse.ArgumentParser]",
) -> None:
    """Add ``act-worktree``: the machine's action on one worktree.

    Args:
        sub: the commands.
    """
    one = sub.add_parser(
        "act-worktree", help="remove a directory that nothing keeps, as ``next`` says"
    )
    one.add_argument("repo")
    one.add_argument("path")
    add_keep_env_file(one)


def add_keep_env_file(
    command: argparse.ArgumentParser,
) -> None:
    """Add ``--keep-env-file``: the file whose paths keep a directory.

    Args:
        command: the command that takes it.
    """
    command.add_argument("--keep-env-file", default="", metavar="FILE")


# A merge queue's branch names the PR it tests (keyword: check-ready).
QUEUE_BRANCH = re.compile(
    r"(?:refs/heads/)?gh-readonly-queue/.+/pr-(?P<queued>[0-9]+)-[0-9a-f]{40}"
    r"|(?P<number>[0-9]+)"
)


def pull_number(text: str) -> int:
    """Read the PR a check runs for: its number, or a merge queue's branch.

    Args:
        text: the number, or ``gh-readonly-queue/<base>/pr-<number>-<sha>``.

    Returns:
        The number.

    Raises:
        argparse.ArgumentTypeError: when it is neither.
    """
    found = QUEUE_BRANCH.fullmatch(text)
    if found is None:
        raise argparse.ArgumentTypeError(f"not a PR or a merge queue branch: {text}")
    return int(found.group("queued") or found.group("number"))


def add_ready(sub: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    """Add ``check-ready``, ``recheck-ready`` and ``review-form``.

    The area is the check a repository requires (keyword: check-ready).

    Args:
        sub: the commands.
    """
    check = sub.add_parser("check-ready")
    check.add_argument("repo")
    check.add_argument("pr", type=pull_number)
    add_hold(check)
    again = sub.add_parser("recheck-ready")
    again.add_argument("repo")
    again.add_argument("number", type=int)
    again.add_argument("--job", default="check-ready")
    form = sub.add_parser("review-form")
    form.add_argument("repo")
    form.add_argument("number", type=int)
    add_options(form)


def add_pressure(sub: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    """Add ``pressure``: the state of the runners of each repository named, alone.

    Args:
        sub: the commands.
    """
    sub.add_parser(
        "pressure",
        help="print the state of the runners of each repository; exit 1 when one "
        "holds a push",
    ).add_argument("repos", nargs="+", metavar="REPO")


def add_lint(sub: "argparse._SubParsersAction[argparse.ArgumentParser]") -> None:
    """Add ``lint pins``: the files named, or ``--discover`` (keyword: lint-pins).

    Args:
        sub: the commands.
    """
    lints = sub.add_parser("lint").add_subparsers(dest="lint", required=True)
    pins = lints.add_parser(
        "pins", help="refuse the inputs of CI that move under a passing commit"
    )
    pins.add_argument("files", nargs="*", metavar="FILE")
    pins.add_argument("--discover", action="count", default=0)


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
    add_stale_branches(sub)
    add_clean_worktrees(sub)
    add_ready(sub)
    add_following(sub)
    add_act_slot(sub)
    add_pressure(sub)
    add_lint(sub)
    for every in (sub.add_parser("census"), sub.add_parser("owner-count")):
        every.add_argument("owner")
        every.add_argument("--repo", action="append", default=[])
    for word in set(repo_words) - {"file-ticket"}:
        one = sub.add_parser(word)
        one.add_argument("repo")
        one.add_argument("number", type=int, nargs="?", default=0)
        add_options(one)
    return top
