"""Rank: the work of every repository of a project as one list (pitboss#627)."""

import dataclasses
import json
import unittest
from collections.abc import Mapping, Sequence

from hamcrest import assert_that, contains_string, equal_to

from pitboss import cli, hub

from . import world
from .cliworld import one_issue
from .cliworld import run as run_with
from .doubles import Answering, Table

DAY = "2026-12-0{}T00:00:00Z"


def row(number: int, day: int, *labels: str) -> Mapping[str, object]:
    """One ticket's row of an open issues answer.

    Args:
        number: the ticket.
        day: the day of December 2026 it was opened.
        *labels: its labels.

    Returns:
        The row.
    """
    return {
        "number": number,
        "state": "open",
        "title": f"T{number}",
        "labels": [{"name": x} for x in labels],
        "created_at": DAY.format(day),
    }


def pull_row(number: int, day: int) -> Mapping[str, object]:
    """One PR's row of an open issues answer.

    Args:
        number: the PR.
        day: the day of December 2026 it was opened.

    Returns:
        The row.
    """
    return {**row(number, day), "pull_request": {}}


def repository(
    rows: Sequence[object],
    thread: Sequence[str] | None = None,
    body: str = world.BODY,
) -> hub.Runner:
    """A repository's answers: its open issues and at most PR 3.

    Args:
        rows: the open issues answer's rows.
        thread: the comments of PR 3, none for no open PR.
        body: the body of PR 3.

    Returns:
        The runner.
    """
    answers = {
        "pulls?state=open": json.dumps([[{"number": 3}] if thread else []]),
        "issues?state=open": json.dumps([rows]),
        "pulls/3/files": world.files("a"),
        "issues/3/comments": world.comments(*(thread or ())),
        "check-runs": world.checks(*world.GREEN),
        "issues/5": one_issue(5, "T5", "x"),
        "issues/7": one_issue(7, "T7", "x"),
        "pulls/3": world.pull(body=body),
    }
    return Answering(inner=Table(answers=answers))


def broken() -> hub.Runner:
    """A repository whose open issues answer is not JSON.

    Returns:
        The runner.
    """
    answers = {
        "pulls?state=open": json.dumps([[]]),
        "issues?state=open": "x",
    }
    return Answering(inner=Table(answers=answers))


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Project:
    """A ``gh`` that answers each repository from its own runner.

    Attributes:
        repos: the runner of each repository, by its name under owner ``o``.
    """

    repos: Mapping[str, hub.Runner]

    def __call__(self, args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of ``gh``.

        Returns:
            The answer of the repository its path names.
        """
        return self.repos[args[-1].split("/")[2]](args)


def rank(**repos: hub.Runner) -> Sequence[str]:
    """Run ``rank`` over the repositories, each named by ``--repo``.

    Args:
        **repos: the runner of each repository, by its name under owner ``o``.

    Returns:
        The lines it printed.
    """
    named = [w for n in repos for w in ("--repo", f"o/{n}")]
    code, out = run_with(cli.main, "rank", *named, call=Project(repos=repos))
    assert_that(code, equal_to(0))
    return out.splitlines()


UNREVIEWED = (world.PLAN_OK,)
REVIEWED = (world.PLAN_OK, world.review())


class TestRank(unittest.TestCase):
    """Rank."""

    def test_three_repositories(self) -> None:
        """A p0 ticket, then a p1 PR's review, then a p2 PR's merge, then reports."""
        lines = rank(
            step=repository([pull_row(3, 1), row(7, 1, "p2")], REVIEWED),
            review=repository([pull_row(3, 2), row(7, 2, "p1")], UNREVIEWED),
            ticket=repository([row(8, 3, "p0")]),
        )
        assert_that(
            lines[0], equal_to("p0 o/ticket PR_CREATE: ticket #8: open a PR for T8")
        )
        assert_that(lines[1], contains_string("p1 o/review REVIEW: PR #3"))
        assert_that(lines[2], equal_to("p2 o/step MERGE: PR #3: merge it"))
        assert_that(lines[3], contains_string("p1 o/review WAIT: ticket #7"))
        assert_that(lines[4], contains_string("p2 o/step WAIT: ticket #7"))
        assert_that(len(lines), equal_to(5))

    def test_a_step_then_the_oldest_ticket(self) -> None:
        """Within a priority a PR's step comes first, then tickets oldest first."""
        rows = [pull_row(3, 9), row(7, 1, "p1"), row(8, 2, "p1"), row(9, 1, "p1")]
        lines = rank(r=repository(rows, REVIEWED))
        assert_that(lines[0], equal_to("p1 o/r MERGE: PR #3: merge it"))
        assert_that(lines[1], contains_string("PR_CREATE: ticket #9"))
        assert_that(lines[2], contains_string("PR_CREATE: ticket #8"))

    def test_leaves_p3_out(self) -> None:
        """A p3 ticket is not worked, so it is not ranked; no label ranks after p2."""
        lines = rank(r=repository([row(8, 1, "p3"), row(9, 2), row(10, 3, "p2")]))
        assert_that(
            lines,
            equal_to(
                [
                    "p2 o/r PR_CREATE: ticket #10: open a PR for T10",
                    "none o/r OWNER: ticket #9: no priority label; "
                    "only the owner sets it, skip",
                ]
            ),
        )

    def test_a_pull_takes_the_priority_of_a_ticket_elsewhere(self) -> None:
        """A PR that fixes a ticket of another repository ranks at that ticket's."""
        body = world.BODY.replace("Fixes #7", "Fixes o/tickets#5")
        lines = rank(
            r=repository([pull_row(3, 1)], REVIEWED, body=body),
            tickets=repository([row(5, 1, "p0"), row(6, 1, "p1")]),
        )
        assert_that(lines[0], equal_to("p0 o/r MERGE: PR #3: merge it"))
        assert_that(lines[1], contains_string("p0 o/tickets PR_CREATE: ticket #5"))

    def test_an_unreadable_answer_ranks_last(self) -> None:
        """An issues answer that cannot be read is said, after what can be ranked."""
        lines = rank(bad=broken(), r=repository([row(8, 1, "p2")]))
        assert_that(lines[0], contains_string("p2 o/r PR_CREATE: ticket #8"))
        assert_that(
            lines[1], contains_string("none o/bad FILE_BUG: #0: fix the parsing")
        )
        assert_that(len(lines), equal_to(2))

    def test_a_bad_row_ranks_alone(self) -> None:
        """A ticket with two priority labels leaves its neighbour's p0 in place."""
        lines = rank(
            a=repository([row(8, 1, "p0"), row(9, 2, "p0", "p1")]),
            b=repository([row(5, 1, "p2")]),
        )
        assert_that(
            lines,
            equal_to(
                [
                    "p0 o/a PR_CREATE: ticket #8: open a PR for T8",
                    "p2 o/b PR_CREATE: ticket #5: open a PR for T5",
                    "none o/a FILE_BUG: #9: fix the parsing issue: "
                    "ISSUE field labels held 'p0,p1'",
                ]
            ),
        )

    def test_a_pull_labels_are_not_read(self) -> None:
        """A PR with two priority labels ranks by the ticket it fixes, as ``next``."""
        labelled = {**pull_row(3, 1), "labels": [{"name": "p0"}, {"name": "p1"}]}
        lines = rank(r=repository([labelled, row(7, 1, "p2")], REVIEWED))
        assert_that(lines[0], equal_to("p2 o/r MERGE: PR #3: merge it"))


def next_lines(rows: Sequence[Mapping[str, object]]) -> Sequence[str]:
    """Run ``next`` over a repository of tickets.

    Args:
        rows: the open issues answer's rows.

    Returns:
        The lines it printed.
    """
    code, out = run_with(cli.main, "next", "o/r", call=repository(rows))
    assert_that(code, equal_to(0))
    return out.splitlines()


class TestNext(unittest.TestCase):
    """The ticket lines of ``next``: p3 withheld, ordered, labeled (pitboss#616)."""

    def test_p3_ticket_gets_no_pr(self) -> None:
        """bats#272 and bats#241 are p3: only the p2 bats#265 is opened a PR for."""
        lines = next_lines([row(272, 3, "p3"), row(265, 2, "p2"), row(241, 1, "p3")])
        assert_that(
            lines,
            equal_to(
                [
                    "PR_CREATE: ticket #265: open a PR for T265; priority p2",
                    "OWNER: ticket #241: p3, never worked; "
                    "only the owner raises it, skip; priority p3",
                    "OWNER: ticket #272: p3, never worked; "
                    "only the owner raises it, skip; priority p3",
                ]
            ),
        )

    def test_ticket_order_is_priority_then_oldest(self) -> None:
        """A newer p2, a p0, an older p2 and a p1 print p0, p1, older p2, newer p2."""
        rows = [row(4, 4, "p2"), row(3, 3, "p0"), row(2, 1, "p2"), row(1, 2, "p1")]
        found = [x.split(":")[1] for x in next_lines(rows)]
        assert_that(
            found, equal_to([" ticket #3", " ticket #1", " ticket #2", " ticket #4"])
        )

    def test_an_unreadable_ticket_is_among_the_tickets(self) -> None:
        """A ticket that cannot be read is a ticket's line, its row unread, so last."""
        lines = next_lines([row(8, 1, "p0", "p1"), row(9, 2, "p2")])
        assert_that(
            lines[0], equal_to("PR_CREATE: ticket #9: open a PR for T9; priority p2")
        )
        assert_that(lines[1], contains_string("FILE_BUG: #8: fix the parsing issue"))
        assert_that(lines[1], contains_string("; priority none"))

    def test_ticket_priority_printed_on_its_line(self) -> None:
        """A ticket's line ends with its priority label, none when it carries none."""
        lines = next_lines([row(8, 1, "p2"), row(9, 2)])
        assert_that(
            lines,
            equal_to(
                [
                    "PR_CREATE: ticket #8: open a PR for T8; priority p2",
                    "OWNER: ticket #9: no priority label; "
                    "only the owner sets it, skip; priority none",
                ]
            ),
        )
