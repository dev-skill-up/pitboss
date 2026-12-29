"""The commands, with gh and git injected."""

import contextlib
import functools
import io
import unittest
from collections.abc import Sequence

from pitboss import cli, digests, hub, numbered, outcomes
import pitboss.ticket_states as ticket_states
from pitboss import kinds

from . import world
from .cliworld import clocked, fake
from .cliworld import run as run_with
from .doubles import PR, Git, Recording, mergeable
from .patterns import asked_with, has, pushed_branch, same

run = functools.partial(run_with, cli.main)

QUEUE_MESSAGE = "Changes must be made through the merge queue"


def failing() -> hub.Runner:
    """A ``gh`` whose merge call fails, and answers the rest as the fake does.

    Returns:
        The runner.
    """
    rest = fake()

    def call(args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of ``gh``.

        Returns:
            The answer.

        Raises:
            outcomes.Failure: the merge call.
        """
        if any(x.endswith("/merge") for x in args):
            raise outcomes.Failure.of(status=1, message=QUEUE_MESSAGE)
        return rest(args)

    return call


def act_after_rejection(*argv: str) -> tuple[int, str, Recording]:
    """Run ``act`` on a PR whose Execution was rejected.

    Args:
        *argv: the arguments after the PR.

    Returns:
        The exit status, what it printed and the ``git`` it was given.
    """
    git = Git()
    bad = world.review(execution="changes needed")
    call = fake(thread=(world.PLAN_OK, bad))
    code, out = run("act", "o/r", "3", *argv, call=call, git=git)
    return code, out, git


class TestCli(unittest.TestCase):
    """Cli."""

    def test_next(self) -> None:
        """Next."""
        code, out = run("next", "--repo", "o/r")
        same(code, 0)
        has(out, "MERGE: PR #3: merge it")
        has(out, "WAIT: ticket #7: wait for PR #3")
        has(out, "PR_CREATE: ticket #8: open a PR for U")

    def test_next_holds_the_merge_under_a_hold(self) -> None:
        """``next --hold`` says the merge is held, read as ``act`` reads its hold."""
        _, out = run("next", "--repo", "o/r", "--hold")
        has(out, "none o/r WAIT: PR #3: merge is held by hold")
        same("MERGE: PR #3" in out, False)

    def test_next_with_an_unparseable_list(self) -> None:
        """Next with an unparseable list."""

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.main(["next", "--repo", "o/r"], fake(broken=True), fake(), clocked())
        has(out.getvalue(), "fix the parsing issue")
        has(out.getvalue(), "#0")

    def test_act_merges(self) -> None:
        """Act merges."""
        call = fake()
        code, out = run("act", "o/r", "3", call=call)
        same(code, 0)
        has(out, "Done")
        same(
            call.written[-1][-4:],
            ["-f", "merge_method=merge", "-f", f"sha={world.HEAD}"],
        )

    def test_act_held_writes_nothing(self) -> None:
        """Act held writes nothing."""
        call = fake()
        _, out = run("act", "o/r", "3", "--hold", call=call)
        has(out, "Waiting")
        same(all(c[1] != "-X" for c in call.calls), True)

    def test_act_reviews_with_tickets(self) -> None:
        """Act reviews with tickets."""
        call = fake(thread=(world.PLAN_OK,))
        run(
            "act",
            "o/r",
            "3",
            "--plan",
            "approved",
            "--execution",
            "changes-needed",
            "--text",
            "why",
            "--overlap-check",
            "none",
            "--quarantine-check",
            "none",
            "--race-check",
            "none",
            call=call,
        )
        body = call.written[-1][-1]
        has(body, "Execution: changes needed")
        has(body, "Ticket: o/r#7 " + digests.text_digest("x"))

    def test_act_plan_check(self) -> None:
        """Act plan check."""
        call = fake(thread=())
        run("act", "o/r", "3", "--verdict", "refused", call=call)
        same(
            call.written[-1][-1],
            f"body=Plan check\nPlan check: refused\nPlan-digest: {world.PLAN}",
        )

    def test_act_ticket(self) -> None:
        """Act ticket."""
        call = fake()
        code, out = run("act-ticket", "o/r", "8", "--branch", "work", call=call)
        has(out, "PR_CREATE")
        asked_with(call, "title=U")
        asked_with(call, "head=work")

    def test_act_ticket_with_a_pr_is_reported(self) -> None:
        """Act ticket with a pr is reported."""
        _, out = run("act-ticket", "o/r", "7")
        has(out, "wait for PR #3")

    def test_file_ticket(self) -> None:
        """File ticket."""
        call = fake()
        args = ("file-ticket", "o/r", "--title", "New", "--priority", "p2")
        code, out = run(*args, call=call)
        same(code, 0)
        asked_with(call, "title=New")
        asked_with(call, "labels[]=p2")

    def test_number_of(self) -> None:
        """Number of."""
        same(numbered.number_of(mergeable(PR)), 3)
        same(numbered.number_of(ticket_states.Unprioritized(number=5)), 5)

    def test_number_of_unparseable(self) -> None:
        """Number of unparseable."""
        bad = kinds.Unparseable(
            number=6, source=kinds.Source.LIST, field="x", value="y"
        )
        same(numbered.number_of(bad), 6)

    def test_cli_refuses_with_a_status(self) -> None:
        """The command line exits 1 and pushes nothing."""
        code, out, git = act_after_rejection("--plan", "changes-needed", "--text", "x")
        same(code, 1)
        has(out, "Refused")
        same(git.calls, [])

    def test_cli_pushes_through_git(self) -> None:
        """The command line pushes from the PR's branch."""
        code, _, git = act_after_rejection()
        same(code, 0)
        pushed_branch(git)


class TestBlock(unittest.TestCase):
    """Block."""

    def test_block_posts_the_dependency(self) -> None:
        """``block`` writes one comment on the PR."""
        call = fake()
        code, out = run(
            "block",
            "o/r",
            "3",
            "--on",
            "bats-lang/pwa#329",
            "--on",
            "#12",
            call=call,
        )
        same(code, 0)
        has(out, "Done")
        has(call.written[-1][-1], "bats-lang/pwa#329, o/r#12")

    def test_block_ticket_edits_the_body(self) -> None:
        """``block-ticket`` patches the body with the line the parser reads."""
        call = fake()
        same(run("block-ticket", "o/r", "7", "--on", "#12", call=call)[0], 0)
        sent = call.written[-1]
        same(
            (sent[3], sent[-1].endswith("until o/r#12.\n")),
            ("repos/o/r/issues/7", True),
        )

    def test_block_ticket_unreadable_writes_nothing(self) -> None:
        """A ticket that cannot be read is named, and nothing is written."""
        call = fake(broken=True)
        got = run("block-ticket", "o/r", "7", "--on", "#12", call=call)
        same((got[0], "o/r#7: Unparseable(source=ISSUE" in got[1]), (1, True))
        same([c for c in call.calls if "PATCH" in c], [])

    def test_cli_prints_it_and_exits_1(self) -> None:
        """The command line prints GitHub's message and exits 1."""
        code, out = run("act", "o/r", "3", call=failing())
        same(code, 1)
        has(out, "Failed")
        has(out, "Changes must be made through the merge queue")
