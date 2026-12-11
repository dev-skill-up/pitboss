"""The command line: each command and what it is given."""

import argparse
import re
from collections.abc import Iterable

from . import kinds, tickets

GRADES = {
    "approved": kinds.Grade.APPROVED,
    "changes-needed": kinds.Grade.CHANGES_NEEDED,
}
VERDICTS = {"ok": kinds.Verdict.OK, "refused": kinds.Verdict.REFUSED}
RULINGS = {"steps": kinds.Ruling.STEPS, "escalate": kinds.Ruling.ESCALATE}


UVX = "uvx --from git+https://github.com/dev-skill-up/pitboss pitboss"
STALE_EPILOG = f"""A branch is deleted only when every PR from it is merged or closed.
The default branch, a protected branch, a branch with an open PR and a branch no PR
was opened from are kept and said so. Without --no-dry-run nothing is deleted.

Dry run:  {UVX} stale-branches OWNER/NAME
Delete:   {UVX} stale-branches OWNER/NAME --no-dry-run
"""


CLEAN_EPILOG = f"""A worktree is removed only when its branch tracks a branch of
OWNER/NAME, neither its branch nor that branch has an open PR, its tree is clean and
every commit of its branch is on a remote. A branch that tracks the default branch
and was never pushed under its own name is kept. A clone, a directory that is not a
worktree, a symbolic link, a detached worktree, a branch that tracks no remote
branch or one whose remote is not OWNER/NAME on github.com are kept and said so.
The removal is git worktree remove: the files git ignores in a removed worktree go
with it.
Without --no-dry-run nothing is removed.

Dry run:  {UVX} clean-worktrees OWNER/NAME DIRECTORY
Remove:   {UVX} clean-worktrees OWNER/NAME DIRECTORY --no-dry-run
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
        help="list or remove the worktrees of a directory whose work is finished",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=CLEAN_EPILOG,
    )
    one.add_argument("repo")
    one.add_argument("directory")
    one.add_argument("--no-dry-run", action="store_true")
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
    add_hold(following)


def add_act_worktree(
    sub: "argparse._SubParsersAction[argparse.ArgumentParser]",
) -> None:
    """Add ``act-worktree``: the machine's action on one worktree.

    Args:
        sub: the commands.
    """
    one = sub.add_parser(
        "act-worktree", help="remove a worktree that holds nothing, as ``next`` says"
    )
    one.add_argument("repo")
    one.add_argument("path")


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
