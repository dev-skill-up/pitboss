"""The commands, with gh and git injected."""

import contextlib
import dataclasses
import io
import json
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, contains_string, equal_to

from pitboss import actions, cli, digests, hub
from pitboss import states as s

from . import world
from .doubles import Git, mergeable

HIGH_LABEL = [{"name": "p1"}]


def one_issue(number: int, title: str, body: str = "") -> str:
    """One open ticket with a priority.

    Args:
        number: the ticket.
        title: its title.
        body: its text.

    Returns:
        The answer for it.
    """
    row = {"number": number, "state": "open", "title": title, "labels": HIGH_LABEL}
    return json.dumps([{**row, "body": body} if body else row])


ISSUES = json.dumps(
    [
        [
            {"number": 7, "state": "open", "title": "T", "labels": HIGH_LABEL},
            {"number": 8, "state": "open", "title": "U", "labels": HIGH_LABEL},
        ]
    ]
)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Fake:
    """A ``gh`` that answers from a table.

    Attributes:
        thread: the comments of PR 3.
        calls: what it was asked.
        broken: answers every call with text that is not JSON.
    """

    thread: Sequence[str] = (world.PLAN_OK, world.review())
    calls: list[Sequence[str]] = dataclasses.field(  # noqa: SLD801, SLD803
        default_factory=list
    )
    broken: bool = False

    def __call__(self, args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of ``gh``.

        Returns:
            The answer.
        """
        self.calls.append(args)
        if self.broken:
            return "x"
        path = args[-1]
        answers = {
            "pulls?state=open": json.dumps([[{"number": 3}]]),
            "issues?state=open": ISSUES,
            "pulls/3/files": world.files("a"),
            "issues/3/comments": world.comments(*self.thread),
            "check-runs": world.checks(*world.GREEN),
            "issues/7": one_issue(7, "T", "x"),
            "issues/8": one_issue(8, "U"),
            "pulls/3": world.pull(),
        }
        return next((v for k, v in answers.items() if path.endswith(k)), "[]")


QUEUE_MESSAGE = "Changes must be made through the merge queue"


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Failing:
    """A ``gh`` whose merge call fails, and answers the rest as the fake does."""

    _rest: Fake = dataclasses.field(default_factory=Fake)

    def __call__(self, args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of ``gh``.

        Returns:
            The answer.

        Raises:
            actions.Failure: the merge call.
        """
        if "merge" in args[-1]:
            raise actions.Failure(status=1, message=QUEUE_MESSAGE)
        return self._rest(args)


def run(
    *argv: str, call: hub.Runner | None = None, git: hub.Runner | None = None
) -> tuple[int, str]:
    """Run a command with the runners faked.

    Args:
        *argv: the command line.
        call: the fake ``gh``.
        git: the fake ``git``.

    Returns:
        The exit status and what it printed.
    """
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(list(argv), call or Fake(), git or Fake())
    return code, out.getvalue()


class TestCli(unittest.TestCase):
    """Cli."""

    def test_next(self) -> None:
        """Next."""
        code, out = run("next", "o/r")
        assert_that(code, equal_to(0))
        assert_that(out, contains_string("MERGE: PR #3: merge it"))
        assert_that(out, contains_string("REPORT: ticket #7: wait for PR #3"))
        assert_that(out, contains_string("PR_CREATE: ticket #8: open a PR for U"))

    def test_next_of_one(self) -> None:
        """Next of one."""
        _, out = run("next", "o/r", "8")
        assert_that(out.strip().count("\n"), equal_to(0))
        assert_that(out, contains_string("ticket #8"))

    def test_next_under_pressure(self) -> None:
        """Next under pressure."""
        _, out = run("next", "o/r", "3", "--pressure")
        assert_that(out, contains_string("held by runner pressure"))

    def test_next_with_an_unparseable_list(self) -> None:
        """Next with an unparseable list."""

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.main(["next", "o/r"], Fake(broken=True), Fake())
        assert_that(  # noqa: SLD801
            out.getvalue(), contains_string("fix the parsing issue")
        )  # noqa: SLD801
        assert_that(out.getvalue(), contains_string("#0"))  # noqa: SLD801

    def test_act_merges(self) -> None:
        """Act merges."""
        call = Fake()
        code, out = run("act", "o/r", "3", call=call)
        assert_that(code, equal_to(0))
        assert_that(out, contains_string("Done"))
        assert_that(call.calls[-1][-2:], equal_to(["-f", "merge_method=merge"]))

    def test_act_held_writes_nothing(self) -> None:
        """Act held writes nothing."""
        call = Fake()
        _, out = run("act", "o/r", "3", "--hold", call=call)
        assert_that(out, contains_string("Reported"))
        assert_that(all(c[1] != "-X" for c in call.calls), equal_to(True))

    def test_act_reviews_with_tickets(self) -> None:
        """Act reviews with tickets."""
        call = Fake(thread=(world.PLAN_OK,))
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
        body = call.calls[-1][-1]
        assert_that(body, contains_string("Execution: changes needed"))
        assert_that(body, contains_string("Ticket: o/r#7 " + digests.text_digest("x")))

    def test_act_plan_check(self) -> None:
        """Act plan check."""
        call = Fake(thread=())
        run("act", "o/r", "3", "--verdict", "refused", call=call)
        assert_that(  # noqa: SLD801
            call.calls[-1][-1],
            equal_to(
                f"body=Plan check\nPlan check: refused\nPlan-digest: {world.PLAN}"
            ),
        )

    def test_act_ticket(self) -> None:
        """Act ticket."""
        call = Fake()
        code, out = run("act-ticket", "o/r", "8", "--branch", "work", call=call)
        assert_that(out, contains_string("PR_CREATE"))
        assert_that("title=U" in call.calls[-1], equal_to(True))  # noqa: SLD801
        assert_that("head=work" in call.calls[-1], equal_to(True))  # noqa: SLD801

    def test_act_ticket_with_a_pr_is_reported(self) -> None:
        """Act ticket with a pr is reported."""
        _, out = run("act-ticket", "o/r", "7")
        assert_that(out, contains_string("wait for PR #3"))

    def test_file_ticket(self) -> None:
        """File ticket."""
        call = Fake()
        args = ("file-ticket", "o/r", "--title", "New", "--priority", "p2")
        code, out = run(*args, call=call)
        assert_that(code, equal_to(0))
        assert_that("title=New" in call.calls[-1], equal_to(True))  # noqa: SLD801
        assert_that("labels[]=p2" in call.calls[-1], equal_to(True))  # noqa: SLD801

    def test_number_of(self) -> None:
        """Number of."""
        pr = s.Handle(  # noqa: SLD801
            number=4, head="h", branch="b", fixes=()
        )  # noqa: SLD801
        assert_that(cli.number_of(mergeable(pr)), equal_to(4))
        assert_that(cli.number_of(s.TicketClosed(number=5)), equal_to(5))

    def test_number_of_unparseable(self) -> None:
        """Number of unparseable."""
        bad = s.Unparseable(number=6, source=s.Source.LIST, field="x", value="y")
        assert_that(cli.number_of(bad), equal_to(6))

    def test_cli_refuses_with_a_status(self) -> None:
        """The command line exits 1 and pushes nothing."""
        git = Git()
        bad = world.review(execution="changes needed")
        code, out = run(
            "act",
            "o/r",
            "3",
            "--plan",
            "changes-needed",
            "--text",
            "x",
            call=Fake(thread=(world.PLAN_OK, bad)),  # noqa: SLD801
            git=git,
        )
        assert_that(code, equal_to(1))
        assert_that(out, contains_string("Refused"))
        assert_that(git.calls, equal_to([]))

    def test_cli_pushes_through_git(self) -> None:
        """The command line pushes from the PR's branch."""
        git = Git()
        bad = world.review(execution="changes needed")
        code, _ = run(
            "act",
            "o/r",
            "3",
            call=Fake(thread=(world.PLAN_OK, bad)),  # noqa: SLD801
            git=git,  # noqa: SLD801
        )
        assert_that(code, equal_to(0))
        assert_that(  # noqa: SLD801
            git.calls[-1], equal_to(["push", "origin", "HEAD:branch"])
        )  # noqa: SLD801


class TestBlock(unittest.TestCase):
    """Block."""

    def test_block_posts_the_dependency(self) -> None:
        """``block`` writes one comment on the PR."""
        call = Fake()
        code, out = run(
            "block", "o/r", "3", "--on", "bats-lang/pwa#329", "--on", "#12", call=call
        )
        assert_that(code, equal_to(0))
        assert_that(out, contains_string("Done"))
        assert_that(call.calls[-1][-1], contains_string("bats-lang/pwa#329, o/r#12"))

    def test_cli_prints_it_and_exits_1(self) -> None:
        """The command line prints GitHub's message and exits 1."""
        code, out = run("act", "o/r", "3", call=Failing())
        assert_that(code, equal_to(1))
        assert_that(out, contains_string("Failed"))
        assert_that(
            out, contains_string("Changes must be made through the merge queue")
        )
