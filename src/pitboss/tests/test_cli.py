"""The commands, with gh and git injected."""

import contextlib
import io
import json
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, contains_string, equal_to

from pitboss import cli, digests, hub
from pitboss import states as s

from . import world as w

ISSUES = json.dumps(
    [
        [
            {"number": 7, "state": "open", "title": "T"},
            {"number": 8, "state": "open", "title": "U"},
        ]
    ]
)


class Fake:
    def __init__(self, thread: Sequence[str] = (w.PLAN_OK, w.review())) -> None:
        self.calls: list[Sequence[str]] = []
        self.thread = thread

    def __call__(self, args: Sequence[str]) -> str:
        self.calls.append(args)
        path = args[-1]
        answers = {
            "pulls?state=open": json.dumps([[{"number": 3}]]),
            "issues?state=open": ISSUES,
            "pulls/3/files": w.files("a"),
            "issues/3/comments": w.comments(*self.thread),
            "check-runs": w.checks(*w.GREEN),
            "issues/7": json.dumps(
                [{"number": 7, "state": "open", "title": "T", "body": "x"}]
            ),
            "issues/8": json.dumps([{"number": 8, "state": "open", "title": "U"}]),
            "pulls/3": w.pull(),
        }
        return next((v for k, v in answers.items() if path.endswith(k)), "[]")


def run(
    *argv: str, call: hub.Runner | None = None, git: hub.Runner | None = None
) -> tuple[int, str]:
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(list(argv), call or Fake(), git or Fake())
    return code, out.getvalue()


class TestCli(unittest.TestCase):
    def test_next(self) -> None:
        code, out = run("next", "o/r")
        assert_that(code, equal_to(0))
        assert_that(out, contains_string("MERGE: PR #3: merge it"))
        assert_that(out, contains_string("REPORT: ticket #7: wait for PR #3"))
        assert_that(out, contains_string("PR_CREATE: ticket #8: open a PR for U"))

    def test_next_of_one(self) -> None:
        _, out = run("next", "o/r", "8")
        assert_that(out.strip().count("\n"), equal_to(0))
        assert_that(out, contains_string("ticket #8"))

    def test_next_under_pressure(self) -> None:
        _, out = run("next", "o/r", "3", "--pressure")
        assert_that(out, contains_string("held by runner pressure"))

    def test_next_with_an_unparseable_list(self) -> None:
        class Broken(Fake):
            def __call__(self, args: Sequence[str]) -> str:
                return "x"

        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            cli.main(["next", "o/r"], Broken(), Fake())
        assert_that(out.getvalue(), contains_string("fix the parsing issue"))
        assert_that(out.getvalue(), contains_string("#0"))

    def test_act_merges(self) -> None:
        call = Fake()
        code, out = run("act", "o/r", "3", call=call)
        assert_that(code, equal_to(0))
        assert_that(out, contains_string("Done"))
        assert_that(call.calls[-1][-2:], equal_to(["-f", "merge_method=merge"]))

    def test_act_held_writes_nothing(self) -> None:
        call = Fake()
        _, out = run("act", "o/r", "3", "--hold", call=call)
        assert_that(out, contains_string("Reported"))
        assert_that(all(c[1] != "-X" for c in call.calls), equal_to(True))

    def test_act_pushes_through_git(self) -> None:
        git = Fake()
        bad = w.review(execution="changes needed")
        run("act", "o/r", "3", call=Fake((w.PLAN_OK, bad)), git=git)
        assert_that(git.calls, equal_to([["push", "origin", "HEAD:branch"]]))

    def test_act_reviews_with_tickets(self) -> None:
        call = Fake((w.PLAN_OK,))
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
            call=call,
        )
        body = call.calls[-1][-1]
        assert_that(body, contains_string("Execution: changes needed"))
        assert_that(body, contains_string("Ticket: o/r#7 " + digests.text_digest("x")))

    def test_act_plan_check(self) -> None:
        call = Fake(())
        run("act", "o/r", "3", "--verdict", "refused", call=call)
        assert_that(
            call.calls[-1][-1], equal_to("body=Plan check\nPlan check: refused")
        )

    def test_act_ticket(self) -> None:
        call = Fake()
        code, out = run("act-ticket", "o/r", "8", "--branch", "work", call=call)
        assert_that(out, contains_string("PR_CREATE"))
        assert_that("title=U" in call.calls[-1], equal_to(True))
        assert_that("head=work" in call.calls[-1], equal_to(True))

    def test_act_ticket_with_a_pr_is_reported(self) -> None:
        _, out = run("act-ticket", "o/r", "7")
        assert_that(out, contains_string("wait for PR #3"))

    def test_file_ticket(self) -> None:
        call = Fake()
        code, out = run("file-ticket", "o/r", "--text", "New", call=call)
        assert_that(code, equal_to(0))
        assert_that(call.calls[-1][-1], equal_to("title=New"))

    def test_number_of(self) -> None:
        pr = s.Handle(number=4, head="h", branch="b", node="n", fixes=())
        assert_that(cli.number_of(s.Mergeable(pr=pr)), equal_to(4))
        assert_that(cli.number_of(s.TicketClosed(number=5)), equal_to(5))

    def test_number_of_unparseable(self) -> None:
        bad = s.Unparseable(number=6, source=s.Source.LIST, field="x", value="y")
        assert_that(cli.number_of(bad), equal_to(6))
