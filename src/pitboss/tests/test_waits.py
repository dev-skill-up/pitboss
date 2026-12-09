"""A state that waits, is the owner's or is a relock is run by its rule (pitboss#611).

The commands read the clock the caller gives, so a wait that outlived its bound is
read as ``Overdue`` and its action runs; ``impossible`` says the owner's states on
their items, and a relock PR is merged when ``bats pins-check`` prints OK.
"""

import contextlib
import dataclasses
import datetime
import io
import json
import unittest
from collections.abc import Mapping, MutableSequence, Sequence

from hamcrest import assert_that, equal_to, starts_with

import pitboss.any_state as any_state
from pitboss.bad import Bad
from pitboss.refusal import unparseable
import pitboss.outcomes as outcomes
import pitboss.overdue as overdue
import pitboss.ranking as ranking
import pitboss.ticket_states as ticket_states
from pitboss import ambients, cli, kinds, machine
from pitboss.expansion import Shell
from pitboss import states as s
from pitboss.kinds import Action as Verb, Awaited, Tag

from . import world
from .cliworld import fake
from .doubles import Writing
from .patterns import has, same, world_pr

NOW = datetime.datetime(2026, 12, 9, 12, 0, tzinfo=datetime.UTC)
RELOCK_BRANCH = "relock/2026-12-08"
RELOCK = "The daily relock (bats-lang/repository-prototype#269)."
PENDING = world.checks(("ci", "in_progress", None))


def ago(hours: float) -> str:
    """Say a time before the clock the commands read.

    Args:
        hours: how long before.

    Returns:
        An ISO 8601 time.
    """
    return (NOW - datetime.timedelta(hours=hours)).isoformat()


def issues(*rows: Mapping[str, object]) -> str:
    """Make the open issues answer.

    Args:
        *rows: the issues and PRs.

    Returns:
        The slurped text.
    """
    return json.dumps([list(rows)])


def pull_row(updated: str) -> Mapping[str, object]:
    """Make the row PR 3 has in the open issues answer.

    Args:
        updated: when it last changed.

    Returns:
        The row.
    """
    return {
        "number": 3,
        "state": "open",
        "pull_request": {},
        "updated_at": updated,
        "created_at": ago(200),
    }


def answers(pull: str, listed: str = "[]", checks: str = "") -> Mapping[str, str]:
    """Make what the repository answers differently for PR 3.

    Args:
        pull: the PR.
        listed: the open issues answer.
        checks: the check runs, the green ones by default.

    Returns:
        The answers by the path they are asked for.
    """
    return {
        "check-runs": checks or world.checks(*world.GREEN),
        "issues?state=open": listed,
        "pulls/3": pull,
    }


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Printing:
    """A shell that prints what it is told, and remembers what it ran.

    Attributes:
        printed: what every command prints.
        ran: the command lines, in order.
    """

    printed: str
    ran: MutableSequence[str] = dataclasses.field(default_factory=list)

    def __call__(self, command: str) -> str:
        """Run a command line.

        Args:
            command: the command line.

        Returns:
            What it printed.
        """
        self.ran.append(command)
        return self.printed


def command(
    argv: Sequence[str],
    table: Mapping[str, str],
    shell: Shell | None = None,
) -> tuple[int, str, Writing]:
    """Run a command against a faked repository, at ``NOW``.

    Args:
        argv: the command line.
        table: what the repository answers.
        shell: the shell, one that prints nothing by default.

    Returns:
        The exit status, what it printed and the ``gh`` it ran.
    """
    gh = fake(runs=table)
    ambient = ambients.Ambient(shell=shell or Printing(printed=""), now=lambda: NOW)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(list(argv), gh, gh, ambient)
    return code, out.getvalue(), gh


def relock_pull() -> str:
    """Make the daily relock's PR 3, green.

    Returns:
        The PR.
    """
    return world.pull(
        body=RELOCK, head={"sha": world.HEAD, "ref": RELOCK_BRANCH}, labels=[]
    )


def nothing_written(
    argv: Sequence[str], table: Mapping[str, str], code: int, text: str
) -> None:
    """Assert that a command exits as said, writes nothing and prints a word.

    Args:
        argv: the command line.
        table: what the repository answers.
        code: the exit status.
        text: what it prints.
    """
    got, out, gh = command(argv, table)
    same((got, gh.written), (code, []))
    has(out, text)


class TestRelock(unittest.TestCase):
    """A green relock PR is merged when ``bats pins-check`` prints OK."""

    def test_it_runs_the_check_in_the_checkout_and_merges(self) -> None:
        """The check reads the base and the head, and the merge follows it."""
        shell = Printing(printed="fetched\nOK: changes only pins\n")
        code, out, gh = command(["act", "o/r", "3"], answers(relock_pull()), shell)
        same(code, 0)
        has(out, "Done(do=<Action.MERGE_RELOCK")
        same(
            shell.ran,
            [
                "git fetch origin main pull/3/head && "
                f"bats pins-check origin/main {world.HEAD}"
            ],
        )
        same([c[-3] for c in gh.written], ["repos/o/r/pulls/3/merge"])

    def test_a_check_that_does_not_print_ok_is_its_own_outcome(self) -> None:
        """Nothing is merged, and the outcome says what the check printed."""
        shell = Printing(
            printed="NOT OK: bats.lock: moves a version past the repository\n"
        )
        code, out, gh = command(["act", "o/r", "3"], answers(relock_pull()), shell)
        same(code, 1)
        has(out, "Unpinned(")
        has(out, "NOT OK: bats.lock")
        same(gh.written, [])

    def test_a_check_that_prints_nothing_is_not_ok(self) -> None:
        """A command that cannot run prints nothing, which is not OK."""
        nothing_written(["act", "o/r", "3"], answers(relock_pull()), 1, "Unpinned(")

    def test_a_relock_waiting_for_its_checks_is_not_merged(self) -> None:
        """A relock with a running check waits, as any PR does."""
        table = answers(relock_pull(), checks=PENDING)
        nothing_written(["act", "o/r", "3"], table, 0, "Waiting(on=<Awaited.CHECK_RUN")

    def test_next_names_the_action_and_rank_puts_it_with_the_work(self) -> None:
        """The relock is an action, so a wait ranks after it."""
        table = answers(relock_pull(), issues(pull_row(ago(1))))
        _, out, _ = command(["next", "o/r", "3"], table)
        has(out, "MERGE_RELOCK: PR #3: a relock PR: run `bats pins-check`")
        _, ranked, _ = command(["rank", "--repo", "o/r"], table)
        assert_that(ranked, starts_with("none o/r MERGE_RELOCK: PR #3"))

    def test_a_relock_holds_under_a_hold(self) -> None:
        """The merge of a relock is held like any merge."""
        table = answers(relock_pull())
        nothing_written(
            ["act", "o/r", "3", "--hold"], table, 0, "Waiting(on=<Awaited.HOLD"
        )


class TestOverdue(unittest.TestCase):
    """A wait that outlived its bound is a state with an action."""

    def test_a_wait_inside_its_bound_waits(self) -> None:
        """A PR whose check began an hour ago waits."""
        table = answers(world.pull(), issues(pull_row(ago(1))), PENDING)
        _, out, _ = command(["next", "o/r", "3"], table)
        has(out, "WAIT: PR #3: wait for the checks ci")

    def test_a_wait_past_its_bound_is_stalled(self) -> None:
        """A PR that has not changed for four hours, waiting on a check run."""
        table = answers(world.pull(), issues(pull_row(ago(4))), PENDING)
        _, out, _ = command(["next", "o/r", "3"], table)
        has(out, "STALLED: PR #3: wait for the checks ci; it waited on CHECK_RUN")
        has(out, "for 4h00m, more than the 3h00m it may")

    def test_rank_takes_the_priority_of_what_the_overdue_item_fixes(self) -> None:
        """A stalled PR that fixes a p1 ticket ranks as p1, as a waiting one does."""
        row = {
            "number": 7,
            "state": "open",
            "title": "T",
            "labels": [{"name": "p1"}],
            "created_at": ago(100),
        }
        table = answers(world.pull(), issues(pull_row(ago(4)), row), PENDING)
        _, out, _ = command(["rank", "--repo", "o/r"], table)
        assert_that(out, starts_with("p1 o/r STALLED: PR #3"))

    def test_the_action_says_so_on_the_item(self) -> None:
        """Acting on it comments on the PR."""
        pull = world.pull(updated_at=ago(5))
        table = answers(pull, checks=PENDING)
        code, out, gh = command(["act", "o/r", "3"], table)
        same(code, 0)
        has(out, "Done(do=<Action.STALLED")
        [call] = gh.written
        same(call[3], "repos/o/r/issues/3/comments")
        has(call[-1], "waited on CHECK_RUN for 5h00m, more than the 3h00m it may")

    def test_a_ticket_waiting_on_a_pr_is_stalled_by_its_own_time(self) -> None:
        """Ticket 7 waits for PR 3, and has not changed for eight days."""
        ticket = {"number": 7, "state": "open", "title": "T", "updated_at": ago(192)}
        row = {**ticket, "labels": [{"name": "p1"}], "body": "x"}
        table = {
            **answers(world.pull(), issues(pull_row(ago(1)), row), PENDING),
            "issues/7": json.dumps([row]),
        }
        _, out, _ = command(["next", "o/r", "7"], table)
        has(out, "STALLED: ticket #7: wait for PR #3; it waited on PULL for 192h00m")

    def test_an_item_that_does_not_say_when_it_changed_never_waits_too_long(
        self,
    ) -> None:
        """No time, no bound."""
        same(overdue.updates("not json"), {})
        same(overdue.time_of_answer("not json"), {})
        same(overdue.time_of_row({"number": 3}), {})

    def test_what_is_not_waiting_is_never_overdue(self) -> None:
        """An action's state, an unparseable one and an overdue one stay as they are."""
        mergeable = s.Mergeable(pr=world_pr())
        bad = unparseable(Bad(kinds.Source.PULL, "f", "v"), 0)
        stuck = overdue.gate(s.Queued(pr=world_pr()), datetime.timedelta(days=1))
        found: list[any_state.State] = [mergeable, bad, stuck]
        again = [overdue.gate(x, datetime.timedelta(days=9)) for x in found]
        same(again, found)
        same(stuck.tag, Tag.OVERDUE)

    def test_the_time_the_caller_does_not_give_outlives_nothing(self) -> None:
        """Without a clock no wait is overdue."""
        queued = s.Queued(pr=world_pr())
        found = overdue.gate_all([queued], {3: NOW}, kinds.EPOCH)
        same(found, [queued])


class TestOwner(unittest.TestCase):
    """``impossible`` says on an item that only the owner can act, and why."""

    def test_an_unprioritized_ticket_says_so_with_the_ruling(self) -> None:
        """The comment holds the brief and the link to the ruling."""
        row = {"number": 9, "state": "open", "title": "T", "labels": [], "body": "x"}
        table = {"issues/9": json.dumps([row])}
        code, out, gh = command(["impossible-ticket", "o/r", "9"], table)
        same(code, 0)
        has(out, "Done(do=<Action.IMPOSSIBLE")
        [call] = gh.written
        same(call[3], "repos/o/r/issues/9/comments")
        has(call[-1], "Only the owner can act on this: ticket #9: no priority label")
        has(
            call[-1],
            f"Ruling: {machine.ruling_of(ticket_states.Unprioritized(number=9))}",
        )

    def test_a_state_that_is_not_the_owners_is_refused(self) -> None:
        """Only an owner's state is said there."""
        nothing_written(
            ["impossible", "o/r", "3"], answers(world.pull()), 1, "Refused("
        )

    def test_act_does_the_same_for_an_owner_state(self) -> None:
        """The state's rule decides, the command does not."""
        row = {"number": 9, "state": "open", "title": "T", "labels": [], "body": "x"}
        code, out, gh = command(
            ["act-ticket", "o/r", "9"], {"issues/9": json.dumps([row])}
        )
        same((code, len(gh.written)), (0, 1))

    def test_owner_states_are_counted_by_their_rule(self) -> None:
        """The census counts the states whose rule is the owner's."""
        row = {"number": 9, "state": "open", "title": "T", "labels": [], "body": "x"}
        table = {
            **answers(world.pull(), issues(row)),
            "orgs/o/repos": json.dumps([[{"full_name": "o/r", "archived": False}]]),
        }
        code, out, _ = command(["owner-count", "o", "--repo", "o/r"], table)
        has(out, "Paused for owner: 1")


class TestBug(unittest.TestCase):
    """An input the parser could not read is a ticket for pitboss."""

    def test_it_is_filed_in_pitboss(self) -> None:
        """The ticket names the source and the field."""
        gh = fake(broken=True)
        ambient = ambients.Ambient(shell=Printing(printed=""), now=lambda: NOW)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["act", "o/r", "3"], gh, gh, ambient)
        same(code, 0)
        [call] = gh.written
        same(call[3], "repos/dev-skill-up/pitboss/issues")
        has(" ".join(call), "could not be read")
        has(" ".join(call), "labels[]=p1")


class TestOutcomes(unittest.TestCase):
    """What a rule that does not act gives."""

    def test_waiting_and_reported(self) -> None:
        """A wait says what it waits on, a rule with nothing pending says its brief."""
        waits = outcomes.Waiting(
            on=Awaited.PULL, until=datetime.timedelta(days=1), brief="b"
        )
        same(waits.on, Awaited.PULL)
        same(outcomes.Reported(brief="b").brief, "b")
        same(ranking.PLACES[None], 3)
        same(machine.ruling_of(s.Mergeable(pr=world_pr())), "")
        assert_that(Verb.MERGE_RELOCK in machine.PRESSURE_HOLDS, equal_to(True))
