"""Stale branches: the parser reads each remote branch into one state."""

import dataclasses
import json
import unittest
from collections.abc import Mapping, Sequence

from hamcrest import assert_that, contains_string

from pitboss import (
    arguments,
    branches,
    cli,
    hub,
    machine,
    outcomes,
    writes,
)
from pitboss.branch_states import Branch, BranchKept, BranchStale, Why
from pitboss.kinds import Action as Verb, Source, Tag

from .cliworld import run
from .doubles import Landing, Table
from .patterns import same


def pull(number: int, state: str, ref: str, origin: str | None = "o/r") -> object:
    """One PR of the answer of ``pulls?state=all``.

    Args:
        number: the PR.
        state: ``open`` or ``closed``.
        ref: the branch it comes from.
        origin: the repository of that branch, none for a deleted fork.

    Returns:
        The row.
    """
    return {
        "number": number,
        "state": state,
        "head": {"ref": ref, "repo": origin and {"full_name": origin}},
    }


PULLS = json.dumps(
    [
        [
            pull(1, "closed", "done"),
            pull(4, "closed", "done"),
            pull(2, "closed", "busy"),
            pull(3, "open", "busy"),
            pull(5, "closed", "forked", "x/r"),
            pull(6, "closed", "forked", None),
        ]
    ]
)
BRANCHES = json.dumps(
    [
        [
            {"name": "main", "protected": False},
            {"name": "guarded", "protected": True},
            {"name": "busy", "protected": False},
            {"name": "done", "protected": False},
            {"name": "forked", "protected": False},
            {"name": "claude/new one", "protected": False},
        ]
    ]
)
REPOSITORY = json.dumps([{"default_branch": "main"}])
STALE = BranchStale(name="done", pull=4, note="its newest PR #4 is merged or closed")


def kept(name: str, why: Why) -> BranchKept:
    """A branch that is kept.

    Args:
        name: the branch.
        why: the reason.

    Returns:
        The state.
    """
    return BranchKept(name=name, why=why, note=branches.BRIEFS[why])


EXPECTED: Sequence[Branch] = [
    *[kept(n, Why.PROTECTED) for n in ("main", "guarded")],
    kept("busy", Why.OPEN_PR),
    STALE,
    *[kept(n, Why.NO_PR) for n in ("forked", "claude/new one")],
]
ANSWERS = {
    "branches": BRANCHES,
    "pulls?state=all": PULLS,
    "repos/o/r": REPOSITORY,
}
BAD = {
    "branches": (("x", PULLS, REPOSITORY), Source.BRANCHES),
    "pulls": ((BRANCHES, "x", REPOSITORY), Source.LIST),
    "repository": ((BRANCHES, PULLS, "x"), Source.REPOS),
    "a state": (
        (BRANCHES, json.dumps([[pull(1, "merged", "a")]]), REPOSITORY),
        Source.PULL,
    ),
}


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Failing:
    """A ``gh`` that answers like the table and refuses every delete."""

    _table: Table = dataclasses.field(default_factory=lambda: Table(answers=ANSWERS))
    _message: str = "403"

    def __call__(self, args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments.

        Returns:
            The answer.
        """
        return self._table(args) if "DELETE" not in args else self.refuse()

    def refuse(self) -> str:
        """Refuse with the message the runner holds.

        Returns:
            Nothing: it raises.

        Raises:
            outcomes.Failure: always.
        """
        raise outcomes.Failure.of(status=1, message=self._message)


def deleted(argv: Sequence[str]) -> Sequence[Sequence[str]]:
    """Run the command and say which deletes it asked of ``gh``.

    Args:
        argv: what follows the command.

    Returns:
        The calls that delete.
    """
    table = Landing(inner=Table(answers=ANSWERS))
    run(cli.main, "stale-branches", *argv, call=table)
    return [list(c) for c in table.calls if "DELETE" in c]


Case = tuple[Sequence[str], hub.Runner, int, str]
REAL = ["o/r", "--no-dry-run"]
CASES: Mapping[str, Case] = {
    "dry": (["o/r"], Table(answers=ANSWERS), 0, "done: would delete"),
    "kept": (["o/r"], Table(answers=ANSWERS), 0, "busy: kept, a PR of it"),
    "real": (REAL, Landing(inner=Table(answers=ANSWERS)), 0, "done: deleted"),
    "lost": (
        REAL,
        Landing(inner=Table(answers=ANSWERS), lands=False),
        2,
        "done: NOT LANDED",
    ),
    "refused": (REAL, Failing(), 1, "done: not deleted: 403"),
    "unreadable": (["o/r"], Table(broken=True), 1, "o/r: Unparseable(source=REPOS"),
}


class TestBranches(unittest.TestCase):
    """Each branch is one state."""

    def test_each_branch_is_stale_or_kept_and_why(self) -> None:
        """Only a branch whose every PR is merged or closed is stale."""
        same(branches.states(BRANCHES, PULLS, REPOSITORY, "o/r"), EXPECTED)

    def test_an_input_that_cannot_be_read_says_which(self) -> None:
        """The state of a bad input names its source."""
        for name, (texts, source) in BAD.items():
            with self.subTest(name):
                found = branches.states(*texts, "o/r")
                same(getattr(found, "source", None), source)

    def test_the_brief_says_the_branch_and_why(self) -> None:
        """A branch's brief is its name, its tag and its note."""
        same(
            branches.brief(STALE),
            "done: stale, its newest PR #4 is merged or closed",
        )
        same(branches.brief(EXPECTED[2]), "busy: kept, a PR of it is open")

    def test_the_machine_deletes_only_a_stale_branch(self) -> None:
        """The rule of a tag is the action."""
        same(machine.next_rule(STALE).do, Verb.DELETE_BRANCH)
        same(machine.next_rule(EXPECTED[0]).do, Verb.REPORT)
        same(STALE.tag, Tag.BRANCH_STALE)


class TestCommand(unittest.TestCase):
    """The command."""

    def test_each_run_says_what_it_did_and_its_status(self) -> None:
        """A dry run says what it would delete; a failure is status 1."""
        for name, (argv, call, status, said) in CASES.items():
            with self.subTest(name):
                code, out = run(cli.main, "stale-branches", *argv, call=call)
                same((code, said in out), (status, True))

    def test_only_a_real_run_deletes(self) -> None:
        """With --no-dry-run the ref of each stale branch is deleted, once."""
        same(deleted(["o/r"]), [])
        same(
            deleted(REAL),
            [["api", "-X", "DELETE", "repos/o/r/git/refs/heads/done"]],
        )

    def test_the_usage_carries_the_exact_line(self) -> None:
        """The usage of the command says how to run it with uvx, dry and not."""
        top = arguments.command_line([])
        said = top.parse_known_args(["stale-branches", "o/r"])[0]
        same(said.no_dry_run, False)
        assert_that(
            arguments.STALE_EPILOG,
            contains_string(f"{arguments.UVX} stale-branches OWNER/NAME"),
        )
        assert_that(arguments.STALE_EPILOG, contains_string("--no-dry-run"))
        assert_that(top.format_help(), contains_string("stale-branches"))

    def test_the_dry_edge_keeps_what_it_was_given(self) -> None:
        """A dry run's edge holds the writes it did not make."""
        edge = hub.Dry(_repo="o/r")
        write = writes.Write(do=Verb.DELETE_BRANCH, branch="done")
        edge.write(write)
        same(edge.kept, [write])
