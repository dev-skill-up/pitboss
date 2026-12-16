"""The edge: what it asks of gh and git, with the runner injected."""

import unittest
from collections.abc import Sequence

from pitboss import actions, hub, parse
from pitboss import handles
from pitboss import kinds
from pitboss.kinds import Action as Verb

from . import world
from .doubles import Table
from .patterns import calls_of, same

# Actions that write through the verbs of the writes they make, and have none.
LOCAL = {
    Verb.MERGE_RELOCK,
    Verb.SPLIT,
    Verb.IMPOSSIBLE,
    Verb.STALLED,
    Verb.FILE_BUG,
    Verb.READ_REFUSED,
    Verb.REMOVE_WORKTREE,
    Verb.ASSIGN,
}


def write(do: Verb, number: int = 0, **texts: str) -> Sequence[Sequence[str]]:
    """Make a write and say what it asked of ``gh``.

    Args:
        do: the action.
        number: the PR or ticket.
        **texts: ``text`` (the comment or title), ``branch`` (the PR's branch),
            ``body`` (the text of a new ticket) and ``label`` (its label).

    Returns:
        The calls.
    """
    fields = actions.Write(
        do=do,
        number=number,
        text=texts.get("text", ""),
        branch=texts.get("branch", ""),
        body=texts.get("body", ""),
        label=texts.get("label", ""),
    )
    return calls_of(fields)


MERGE = [
    "api",
    "-X",
    "PUT",
    "repos/o/r/pulls/3/merge",
    "-f",
    "merge_method=merge",
    "-f",
    "sha=",
]
COMMENT = ["api", "-X", "POST", "repos/o/r/issues/3/comments", "-f", "body=a\nb"]


ANSWERS = {
    "comments": world.comments("x"),
    "check-runs": world.checks(),
    "issues/7": '[{"body": "t"}]',
    "pulls/3": world.pull(),
}


class TestHub(unittest.TestCase):
    """Hub."""

    def test_merge(self) -> None:
        """Merge."""
        same(write(Verb.MERGE, number=3), [MERGE])

    def test_enqueue(self) -> None:
        """Auto-merge is enabled by the merge method, through the ccr route."""
        same(
            write(Verb.ENQUEUE, number=3),
            [
                [
                    "api",
                    "-X",
                    "PUT",
                    "repos/o/r/pulls/3/ccr/auto_merge",
                    "-f",
                    "merge_method=merge",
                ]
            ],
        )

    def test_comment_forms(self) -> None:
        """Comment forms."""
        for do in (Verb.REVIEW, Verb.PLAN_CHECK, Verb.RULING):
            same(write(do, number=3, text="a\nb"), [COMMENT])

    def test_update_branch(self) -> None:
        """Update branch."""
        same(
            write(Verb.UPDATE_BRANCH, number=3),
            [["api", "-X", "PUT", "repos/o/r/pulls/3/update-branch"]],
        )

    def test_pr_create(self) -> None:
        """Pr create."""
        call = write(Verb.PR_CREATE, text="T", branch="work")[0]
        same(
            list(call[4:]),
            [
                "-f",
                "head=work",
                "-f",
                "base=main",
                "-f",
                "title=T",
                "-f",
                "draft=true",
            ],
        )

    def test_file_ticket(self) -> None:
        """File ticket."""
        sent = write(Verb.FILE_TICKET, text="T", body="B", label="p1")[0]
        same([x for x in sent if "=" in x], ["title=T", "body=B", "labels[]=p1"])

    def test_dispatch(self) -> None:
        """Dispatch."""
        call = write(Verb.DISPATCH, branch="br")[0]
        same(call[3], "repos/o/r/actions/workflows/check.yml/dispatches")
        same(call[-1], "ref=br")

    def test_undraft(self) -> None:
        """Undraft."""
        call = write(Verb.UNDRAFT, number=3)[0]
        same(call, ["api", "-X", "POST", "repos/o/r/pulls/3/ccr/ready_for_review"])

    def test_every_write_is_rest(self) -> None:
        """No action asks ``gh`` for graphql, and each is a call under the repo."""
        gh = {
            do
            for do in Verb
            if do not in {Verb.PUSH, Verb.PINS_CHECK} and do not in LOCAL
        }
        same(set(hub.ROUTES), gh)
        for do in gh:
            number = 0 if do is Verb.FILE_TICKET else 3
            call = write(do, number=number, text="t", branch="b")[0]
            same("graphql" in call, False)
            same(call[:2], ["api", "-X"])
            same(call[3].startswith("repos/o/r/"), True)

    def test_fetch(self) -> None:
        """Fetch."""
        fake = Table(answers={"pulls/3/files": world.files("a"), **ANSWERS})
        texts = hub.fetch(fake, "o/r", 3)
        same(texts.files, world.files("a"))
        same(texts.tickets, [(handles.Ref(repo="o/r", number=7), '[{"body": "t"}]')])
        same(all(c[:3] == ["api", "--paginate", "--slurp"] for c in fake.calls), True)
        paths = [c[-1] for c in fake.calls]
        same(f"repos/o/r/commits/{world.HEAD}/check-runs" in paths, True)

    def test_fetch_of_unreadable_pull_asks_no_checks(self) -> None:
        """Fetch of unreadable pull asks no checks."""
        texts = hub.fetch(Table(answers={"pulls/3": "[]"}), "o/r", 3)
        same(texts.checks, "[]")
        found = parse.pull(texts, "o/r", 3)
        same(isinstance(found, kinds.Unparseable), True)

    def test_call_program(self) -> None:
        """Call program."""
        same(hub.call_program("echo", ["hi"]), "hi\n")
        same(hub.call_gh(["--version"]).startswith("gh"), True)
        same("git version" in hub.call_git(["--version"]), True)

    def test_a_program_runs_in_the_directory_named(self) -> None:
        """A build of a package runs where its ``bats.toml`` is (pitboss#705)."""
        same(hub.program_in("pwd", "/")([]), "/\n")

    def test_fetch_reads_the_rules_of_the_base(self) -> None:
        """The edge asks for the rules of the PR's base branch."""
        fake = Table(answers={"pulls/3": world.pull()})
        hub.fetch(fake, "o/r", 3)
        same(
            ["api", "--paginate", "--slurp", "repos/o/r/rules/branches/main"]
            in [list(c) for c in fake.calls],
            True,
        )
