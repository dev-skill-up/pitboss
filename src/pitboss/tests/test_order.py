"""``next``: the work of every repository named, as one list in one order (#654)."""

import dataclasses
import json
import unittest
from collections.abc import Mapping, Sequence

from hamcrest import assert_that, contains_string, equal_to

from pitboss import cli, hub
from pitboss.markup import RULE

from . import cliworld, world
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
    pull: str = "",
) -> hub.Runner:
    """A repository's answers: its open issues and at most PR 3.

    Args:
        rows: the open issues answer's rows.
        thread: the comments of PR 3, none for no open PR.
        body: the body of PR 3.
        pull: PR 3's answer, one with that body by default.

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
        "pulls/3": pull or world.pull(body=body),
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
            The answer of the repository its path names, in any case, as GitHub's.
        """
        return self.repos[args[-1].split("/")[2].lower()](args)


def next_lines(**repos: hub.Runner) -> Sequence[str]:
    """Run ``next`` over the repositories, each named by ``--repo``.

    Args:
        **repos: the runner of each repository, by its name under owner ``o``.

    Returns:
        The lines it printed.
    """
    named = [w for n in repos for w in ("--repo", f"o/{n}")]
    code, out = run_with(cli.main, "next", *named, call=Project(repos=repos))
    assert_that(code, equal_to(0))
    return out.splitlines()


def fixing(ticket: str) -> Sequence[str]:
    """Run ``next`` over PR 3 of ``o/r``, which fixes a ticket, and ``o/tickets``.

    Args:
        ticket: the ticket the PR's body names, as ``owner/name#number``.

    Returns:
        The lines it printed; ``o/tickets`` has the p0 ticket 5 and the p1 ticket 6.
    """
    body = world.BODY.replace("Fixes #7", f"Fixes {ticket}")
    return next_lines(
        r=repository([pull_row(3, 1)], REVIEWED, body=body),
        tickets=repository([row(5, 1, "p0"), row(6, 1, "p1")]),
    )


UNREVIEWED = (world.PLAN_OK,)
REVIEWED = (world.PLAN_OK, world.review())


class TestOrder(unittest.TestCase):
    """The one order of work: ``ranking.key``, p3 left out."""

    def test_three_repositories(self) -> None:
        """A p0 ticket, then a p1 PR's review, then a p2 PR's merge, then reports."""
        lines = next_lines(
            step=repository([pull_row(3, 1), row(7, 1, "p2")], REVIEWED),
            review=repository([pull_row(3, 2), row(7, 2, "p1")], UNREVIEWED),
            ticket=repository([row(8, 3, "p0")]),
        )
        assert_that(
            lines[0],
            equal_to(f"p0 o/ticket PR_CREATE: ticket #8: open a PR for T8; {RULE}"),
        )
        assert_that(lines[1], contains_string("p1 o/review REVIEW: PR #3"))
        assert_that(lines[2], equal_to("p2 o/step MERGE: PR #3: merge it"))
        assert_that(lines[3], contains_string("p1 o/review WAIT: ticket #7"))
        assert_that(lines[4], contains_string("p2 o/step WAIT: ticket #7"))
        assert_that(len(lines), equal_to(5))

    def test_a_step_then_the_oldest_ticket(self) -> None:
        """Within a priority a PR's step comes first, then tickets oldest first."""
        rows = [pull_row(3, 9), row(7, 1, "p1"), row(8, 2, "p1"), row(9, 1, "p1")]
        lines = next_lines(r=repository(rows, REVIEWED))
        assert_that(lines[0], equal_to("p1 o/r MERGE: PR #3: merge it"))
        assert_that(lines[1], contains_string("PR_CREATE: ticket #9"))
        assert_that(lines[2], contains_string("PR_CREATE: ticket #8"))

    def test_leaves_p3_out(self) -> None:
        """A p3 ticket is not worked, so it is not ranked; no label ranks after p2."""
        lines = next_lines(r=repository([row(8, 1, "p3"), row(9, 2), row(10, 3, "p2")]))
        assert_that(
            lines,
            equal_to(
                [
                    f"p2 o/r PR_CREATE: ticket #10: open a PR for T10; {RULE}",
                    "none o/r OWNER: ticket #9: no priority label; "
                    "only the owner sets it, skip",
                ]
            ),
        )

    def test_a_pull_takes_the_priority_of_a_ticket_elsewhere(self) -> None:
        """A PR that fixes a ticket of another repository ranks at that ticket's."""
        lines = fixing("o/tickets#5")
        assert_that(lines[0], equal_to("p0 o/r MERGE: PR #3: merge it"))
        assert_that(lines[1], contains_string("p0 o/tickets PR_CREATE: ticket #5"))

    def test_a_fixed_repository_is_named_in_any_case(self) -> None:
        """``Fixes O/Tickets#5`` is ticket 5 of ``--repo o/tickets`` (#630)."""
        assert_that(fixing("O/Tickets#5")[0], equal_to("p0 o/r MERGE: PR #3: merge it"))

    def test_an_unreadable_answer_ranks_last(self) -> None:
        """An issues answer that cannot be read is said, after what can be ranked."""
        lines = next_lines(bad=broken(), r=repository([row(8, 1, "p2")]))
        assert_that(lines[0], contains_string("p2 o/r PR_CREATE: ticket #8"))
        assert_that(
            lines[1], contains_string("none o/bad FILE_BUG: #0: fix the parsing")
        )
        assert_that(len(lines), equal_to(2))

    def test_a_bad_row_ranks_alone(self) -> None:
        """A ticket with two priority labels leaves its neighbour's p0 in place."""
        lines = next_lines(
            a=repository([row(8, 1, "p0"), row(9, 2, "p0", "p1")]),
            b=repository([row(5, 1, "p2")]),
        )
        assert_that(
            lines,
            equal_to(
                [
                    f"p0 o/a PR_CREATE: ticket #8: open a PR for T8; {RULE}",
                    f"p2 o/b PR_CREATE: ticket #5: open a PR for T5; {RULE}",
                    "none o/a FILE_BUG: #9: fix the parsing issue: "
                    "ISSUE field labels held 'p0,p1'",
                ]
            ),
        )

    def test_nothing_to_list_prints_nothing(self) -> None:
        """A repository with no open item prints no line, not an empty one (#631)."""
        named = ("--repo", "o/r")
        call = Project(repos={"r": repository([])})
        assert_that(run_with(cli.main, "next", *named, call=call), equal_to((0, "")))

    def test_a_relock_ranks_before_the_tickets(self) -> None:
        """An open relock holds the next one, so its merge comes first (#674)."""
        relock = repository([pull_row(3, 9)], UNREVIEWED, pull=cliworld.relock_pull())
        lines = next_lines(r=relock, t=repository([row(8, 1, "p0")]))
        assert_that(lines[0], contains_string("p0 o/r MERGE_RELOCK: PR #3"))

    def test_a_pull_labels_are_not_read(self) -> None:
        """A PR with two priority labels is placed by the ticket it fixes."""
        labelled = {**pull_row(3, 1), "labels": [{"name": "p0"}, {"name": "p1"}]}
        lines = next_lines(r=repository([labelled, row(7, 1, "p2")], REVIEWED))
        assert_that(lines[0], equal_to("p2 o/r MERGE: PR #3: merge it"))


class TestTickets(unittest.TestCase):
    """The tickets of one repository: p3 left out, then priority, then oldest."""

    def test_p3_ticket_is_not_listed(self) -> None:
        """bats#272 and bats#241 are p3: only the p2 bats#265 is listed (#616)."""
        rows = [row(272, 3, "p3"), row(265, 2, "p2"), row(241, 1, "p3")]
        lines = next_lines(r=repository(rows))
        assert_that(
            lines,
            equal_to([f"p2 o/r PR_CREATE: ticket #265: open a PR for T265; {RULE}"]),
        )

    def test_ticket_order_is_priority_then_oldest(self) -> None:
        """A newer p2, a p0, an older p2 and a p1 print p0, p1, older p2, newer p2."""
        rows = [row(4, 4, "p2"), row(3, 3, "p0"), row(2, 1, "p2"), row(1, 2, "p1")]
        found = [x.split(":")[1] for x in next_lines(r=repository(rows))]
        assert_that(
            found, equal_to([" ticket #3", " ticket #1", " ticket #2", " ticket #4"])
        )


# PR 3 fixes the p2 ticket 7 and is reviewed; PR 4 fixes the p0 ticket 5 and is not.
# Tickets 8 and 9 are p1 of the same age, ticket 6 an older p1; 10 is p3 and 11
# carries no label (pitboss#654).
MIXED = [
    pull_row(3, 1),
    pull_row(4, 2),
    row(5, 1, "p0"),
    row(7, 1, "p2"),
    row(8, 3, "p1"),
    row(9, 3, "p1"),
    row(6, 2, "p1"),
    row(10, 1, "p3"),
    row(11, 1),
]
MIXED_ANSWERS = {
    "pulls?state=open": json.dumps([[{"number": 3}, {"number": 4}]]),
    "issues?state=open": json.dumps([MIXED]),
    "pulls/3/files": world.files("a"),
    "pulls/4/files": world.files("a"),
    "issues/3/comments": world.comments(*REVIEWED),
    "issues/4/comments": world.comments(*UNREVIEWED),
    "check-runs": world.checks(*world.GREEN),
    "issues/5": one_issue(5, "T5", "x"),
    "issues/7": one_issue(7, "T7", "x"),
    "pulls/3": world.pull(),
    "pulls/4": world.pull(number=4, body=world.BODY.replace("#7", "#5")),
}
# The work by priority, a PR's step before a new PR, the oldest first and two of
# the same age as read; then the waits and the owner's the same way; no p3.
ONE_LIST = [
    "p0 o/m PR #4",
    "p0 o/t ticket #8",
    "p1 o/t ticket #6",
    "p1 o/m ticket #6",
    "p1 o/t ticket #5",
    "p1 o/m ticket #8",
    "p1 o/m ticket #9",
    "p2 o/m PR #3",
    "p0 o/m ticket #5",
    "p2 o/m ticket #7",
    "none o/m ticket #11",
]


def placed(line: str) -> str:
    """Say an item of a line of ``next``: its priority, repository and number.

    Args:
        line: the line.

    Returns:
        The words.
    """
    priority, repo, _, kind, number = line.split()[:5]
    return f"{priority} {repo} {kind} {number.rstrip(':')}"


class TestOneList(unittest.TestCase):
    """``next`` over several repositories prints one list by ``ranking.key``."""

    def test_two_repositories_are_one_list(self) -> None:
        """PRs and tickets of mixed priority and age, of two repositories, in order."""
        tickets = [row(5, 2, "p1"), row(6, 1, "p1"), row(7, 1, "p3"), row(8, 4, "p0")]
        mixed = Answering(inner=Table(answers=MIXED_ANSWERS))
        lines = next_lines(m=mixed, t=repository(tickets))
        assert_that([placed(x) for x in lines], equal_to(ONE_LIST))
