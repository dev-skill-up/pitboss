"""A state that waits, is the owner's or is a relock is run by its rule (pitboss#611).

The commands read the clock the caller gives, so a wait that outlived its bound is
read as ``Overdue`` and its action runs; ``impossible`` says the owner's states on
their items, and a green relock PR is merged when ``bats pins-check`` exits zero.
"""

import contextlib
import datetime
import io
import json
import unittest
from collections.abc import Mapping, Sequence

from hamcrest import assert_that, equal_to, starts_with

import pitboss.any_state as any_state
from pitboss.bad import Bad
from pitboss.refusal import unparseable
import pitboss.outcomes as outcomes
import pitboss.overdue as overdue
import pitboss.ranking as ranking
from pitboss.runner import Runner
import pitboss.ticket_states as ticket_states
from pitboss import ambients, cli, kinds, machine
from pitboss import states as s
from pitboss.kinds import Action as Verb, Awaited, Tag

from . import world
from . import doubles as dbl
from . import cliworld
from .cliworld import fake
from .patterns import has, same, status_row, world_pr


def act_ticket(row: Mapping[str, object]) -> tuple[int, str, dbl.Writing]:
    """Act on ticket 9.

    Args:
        row: what the repository answers for it.

    Returns:
        The exit status, what was printed and the writer.
    """
    return command(["act-ticket", "o/r", "9"], {"issues/9": json.dumps([row])})


def command(
    argv: Sequence[str],
    table: Mapping[str, str],
    programs: tuple[Runner, Runner] | None = None,
) -> tuple[int, str, dbl.Writing]:
    """Run a command against a faked repository, at the clock of ``cliworld``.

    Args:
        argv: the command line.
        table: what the repository answers.
        programs: the ``git`` and the ``bats`` that were run, by default ones that
            succeed.

    Returns:
        The exit status, what it printed and the ``gh`` it ran.
    """
    gh = fake(runs=table)
    git, bats = programs or (dbl.Program(), dbl.Program())
    ambient = ambients.Ambient(
        shell=lambda line: "", bats=bats, now=lambda: cliworld.NOW
    )
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(list(argv), gh, git, ambient)
    return code, out.getvalue(), gh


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


# The checkouts ``bats pins-check`` looks the pins up in (pitboss#688).
CHECKOUTS = ("--compiler", "/w/bats", "--repository", "/w/repository-prototype")
CHECKED = ["pins-check", "origin/main", world.HEAD, *CHECKOUTS]
FETCHED = [["rev-parse", "--is-shallow-repository"], ["fetch", "origin", "main", "pull/3/head"]]


def relocked(
    git: Runner,
    bats: Runner,
    table: Mapping[str, str] | None = None,
    named: Sequence[str] = CHECKOUTS,
) -> tuple[int, str, dbl.Writing]:
    """Act on the relock PR with the programs it runs given.

    Args:
        git: the ``git`` it runs.
        bats: the ``bats`` it runs.
        table: what the repository answers, the green relock's by default.
        named: the checkouts on the command line, both by default.

    Returns:
        The exit status, what it printed and the ``gh`` it ran.
    """
    answered = table or cliworld.answers(cliworld.relock_pull())
    return command(["act", "o/r", "3", *named], answered, (git, bats))


def refused(named: Sequence[str], git: Runner, said: str) -> None:
    """Assert that the relock is refused before ``bats`` runs, and nothing is written.

    Args:
        named: the checkouts on the command line.
        git: the ``git`` it runs.
        said: what the refusal says.
    """
    bats = dbl.Program()
    code, out, gh = relocked(git, bats, None, named)
    same((code, bats.ran, gh.written), (1, [], []))
    has(out, "Refused(do=<Action.MERGE_RELOCK")
    has(out, said)


def gated(state: str = "pending") -> Mapping[str, str]:
    """Make what the repository answers for a green relock whose gate is not green.

    Args:
        state: the gate's status.

    Returns:
        The answers by the path they are asked for.
    """
    rows = json.dumps([status_row("adversarial-review", state)])
    return {**cliworld.answers(cliworld.relock_pull()), "/status": rows}


def unpinned(table: Mapping[str, str] | None, said: str) -> None:
    """Assert that a pins-check that fails is ``Unpinned`` and writes nothing.

    Args:
        table: what the repository answers, the green relock's by default.
        said: what the check says.
    """
    bats = dbl.Program(status=1, message=said)
    code, out, gh = relocked(dbl.Clone(), bats, table)
    same((code, gh.written), (1, []))
    has(out, "Unpinned(")
    has(out, said)


class TestRelock(unittest.TestCase):
    """A green relock PR is merged when ``bats pins-check`` exits zero."""

    def test_it_runs_the_check_in_the_checkout_and_merges(self) -> None:
        """The check reads the base and the head, and the merge follows it."""
        git = dbl.Clone()
        bats = dbl.Program()
        code, out, gh = relocked(git, bats)
        same(code, 0)
        has(out, "Done(do=<Action.MERGE_RELOCK")
        same(git.ran, FETCHED)
        same(bats.ran, [CHECKED])
        same([c[3] for c in gh.written], ["repos/o/r/pulls/3/merge"])

    def test_a_shallow_clone_is_made_whole_by_the_fetch(self) -> None:
        """The merge base of the base and the head is in the clone (pitboss#688)."""
        git = dbl.Clone(shallow="true")
        code, _, _ = relocked(git, dbl.Program())
        same(code, 0)
        same(git.ran[1], ["fetch", "--unshallow", "origin", "main", "pull/3/head"])

    def test_a_relock_without_the_compiler_is_refused(self) -> None:
        """``bats pins-check`` looks a pin of bats up in a clone of bats."""
        named = CHECKOUTS[2:]
        refused(named, dbl.Clone(), "--compiler <dir>, a clone of bats-lang/bats")

    def test_a_relock_without_the_repository_is_refused(self) -> None:
        """``bats pins-check`` looks a pin of the packages up in their clone."""
        named = CHECKOUTS[:2]
        said = "--repository <dir>, a clone of bats-lang/repository-prototype"
        refused(named, dbl.Clone(), said)

    def test_a_relock_with_neither_says_both_and_runs_no_git(self) -> None:
        """Both are said at once, and nothing is fetched."""
        git = dbl.Clone()
        refused((), git, "--compiler <dir>, a clone of bats-lang/bats; --repository")
        same(git.ran, [])

    def test_a_relock_outside_a_clone_is_refused(self) -> None:
        """The check reads the PR's history from the directory it is run in."""
        git = dbl.Program(status=128, message="fatal: not a git repository")
        refused(CHECKOUTS, git, "run it in a clone of o/r")
        has(relocked(git, dbl.Program())[1], "fatal: not a git repository")

    def test_a_check_that_exits_non_zero_is_its_own_outcome(self) -> None:
        """Nothing is merged, and the outcome says what the check said."""
        unpinned(None, "NOT OK: bats.lock: moves a version")

    def test_a_fetch_that_fails_is_a_failure_and_the_check_is_not_run(self) -> None:
        """The program's status and message are the outcome; no pins-check, no merge."""
        git = dbl.Clone(status=128, message="fatal: couldn't find remote ref")
        bats = dbl.Program()
        code, out, gh = relocked(git, bats)
        same(code, 1)
        has(out, "Failed(")
        has(out, "status=128")
        has(out, "couldn't find remote ref")
        same((bats.ran, gh.written), ([], []))

    def test_a_pending_or_failed_gate_names_the_action_that_sets_it(self) -> None:
        """A relock whose gate is pending or failed is reviewed (#612, #643)."""
        for state in ("pending", "failure"):
            _, out, _ = command(["next", "--repo", "o/r"], gated(state))
            has(out, "GATE_RELOCK: PR #3: a relock PR whose gate is pending")

    def test_a_failed_gate_is_not_named_among_the_failed_checks(self) -> None:
        """A relock with a red ``ci`` and a failed gate is told to fix ``ci`` only."""
        red = world.checks(("ci", "completed", "failure"))
        table = {**gated("failure"), "check-runs": red}
        has(command(["next", "--repo", "o/r"], table)[1], "failed checks ci\n")

    def test_the_action_posts_the_gate_review_of_the_head_after_the_check(
        self,
    ) -> None:
        """The comment is in the gate's form, names the head, and no merge follows."""
        bats = dbl.Program()
        code, out, gh = relocked(dbl.Clone(), bats, gated())
        same(code, 0)
        has(out, "Done(do=<Action.GATE_RELOCK")
        same(bats.ran, [CHECKED])
        [call] = gh.written
        same(call[3], "repos/o/r/issues/3/comments")
        has(call[-1], "body=## Adversarial review")
        has(call[-1], f"Reviewed: {world.HEAD}")
        has(call[-1], "Verdict: approved")

    def test_a_failed_check_posts_no_review(self) -> None:
        """The gate is not set from a pins-check that exits non-zero."""
        unpinned(gated(), "NOT OK")

    def test_after_the_review_the_relock_waits_for_the_status_not_the_merge(
        self,
    ) -> None:
        """With the review posted GitHub would refuse the merge: it is not asked."""
        _, _, gh = relocked(dbl.Clone(), dbl.Program(), gated())
        review = gh.written[0][-1].removeprefix("body=")
        table = {**gated(), "issues/3/comments": world.comments(review)}
        _, out, _ = command(["next", "--repo", "o/r"], table)
        has(out, "WAIT: PR #3: wait for the checks adversarial-review")

    def test_the_merge_names_the_head_the_check_read(self) -> None:
        """A push after the check is refused by GitHub (409), not merged."""
        bats = dbl.Program()
        _, _, gh = relocked(dbl.Clone(), bats)
        [call] = gh.written
        same(call[-2:], ["-f", f"sha={bats.ran[0][2]}"])

    def test_a_relock_waiting_for_its_checks_is_not_merged(self) -> None:
        """A relock with a running check waits, as any PR does."""
        table = cliworld.answers(cliworld.relock_pull(), checks=cliworld.PENDING)
        nothing_written(["act", "o/r", "3"], table, 0, "Waiting(on=<Awaited.CHECK_RUN")

    def test_next_names_the_action_and_orders_it_with_the_work(self) -> None:
        """The relock is an action, so a wait comes after it."""
        table = cliworld.queued(cliworld.relock_pull(), 1)
        _, out, _ = command(["next", "--repo", "o/r"], table)
        assert_that(
            out,
            starts_with(
                "p0 o/r MERGE_RELOCK: PR #3: a relock PR: run `bats pins-check`"
            ),
        )

    def test_a_relock_holds_under_a_hold(self) -> None:
        """The merge of a relock is held like any merge."""
        table = cliworld.answers(cliworld.relock_pull())
        nothing_written(
            ["act", "o/r", "3", "--hold"], table, 0, "Waiting(on=<Awaited.HOLD"
        )


class TestOverdue(unittest.TestCase):
    """A wait that outlived its bound is a state with an action."""

    def test_a_wait_inside_its_bound_waits(self) -> None:
        """A PR whose check began an hour ago waits."""
        table = cliworld.queued(world.pull(), 1, checks=cliworld.PENDING)
        _, out, _ = command(["next", "--repo", "o/r"], table)
        has(out, "WAIT: PR #3: wait for the checks ci")

    def test_a_wait_past_its_bound_is_stalled(self) -> None:
        """A PR that has not changed for four hours, waiting on a check run."""
        table = cliworld.queued(world.pull(), 4, checks=cliworld.PENDING)
        _, out, _ = command(["next", "--repo", "o/r"], table)
        has(out, "STALLED: PR #3: wait for the checks ci; it waited on CHECK_RUN")
        has(out, "for 4h00m, more than the 3h00m it may")

    def test_next_takes_the_priority_of_what_the_overdue_item_fixes(self) -> None:
        """A stalled PR that fixes a p1 ticket is placed as p1, as a waiting one is."""
        row = {
            "number": 7,
            "state": "open",
            "title": "T",
            "labels": [{"name": "p1"}],
            "created_at": cliworld.ago(100),
        }
        table = cliworld.queued(world.pull(), 4, row, checks=cliworld.PENDING)
        _, out, _ = command(["next", "--repo", "o/r"], table)
        assert_that(out, starts_with("p1 o/r STALLED: PR #3"))

    def test_the_action_says_so_on_the_item(self) -> None:
        """Acting on it comments on the PR."""
        pull = world.pull(updated_at=cliworld.ago(5))
        table = cliworld.answers(pull, checks=cliworld.PENDING)
        code, out, gh = command(["act", "o/r", "3"], table)
        same(code, 0)
        has(out, "Done(do=<Action.STALLED")
        [call] = gh.written
        same(call[3], "repos/o/r/issues/3/comments")
        has(call[-1], "waited on CHECK_RUN for 5h00m, more than the 3h00m it may")

    def test_a_ticket_waiting_on_a_pr_is_stalled_by_its_own_time(self) -> None:
        """Ticket 7 waits for PR 3, and has not changed for eight days."""
        ticket = {
            "number": 7,
            "state": "open",
            "title": "T",
            "updated_at": cliworld.ago(192),
        }
        row = {**ticket, "labels": [{"name": "p1"}], "body": "x"}
        table = {
            **cliworld.queued(world.pull(), 1, row, checks=cliworld.PENDING),
            "issues/7": json.dumps([row]),
        }
        _, out, _ = command(["next", "--repo", "o/r"], table)
        has(out, "STALLED: ticket #7: wait for PR #3; it waited on PULL for 192h00m")

    def test_a_closed_ticket_is_no_work_item(self) -> None:
        """Acting on it says so and writes nothing."""
        row = {"number": 9, "state": "closed", "title": "T", "labels": [], "body": ""}
        code, out, gh = act_ticket(row)
        same((code, gh.written), (0, []))
        has(out, "closed: no work item, nothing to do")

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
        found = overdue.gate_all([queued], {3: cliworld.NOW}, kinds.EPOCH)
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
            ["impossible", "o/r", "3"], cliworld.answers(world.pull()), 1, "Refused("
        )

    def test_act_does_the_same_for_an_owner_state(self) -> None:
        """The state's rule decides, the command does not."""
        row = {"number": 9, "state": "open", "title": "T", "labels": [], "body": "x"}
        code, _, gh = act_ticket(row)
        same((code, len(gh.written)), (0, 1))

    def test_owner_states_are_counted_by_their_rule(self) -> None:
        """The census counts the states whose rule is the owner's."""
        row = {"number": 9, "state": "open", "title": "T", "labels": [], "body": "x"}
        table = {
            **cliworld.answers(world.pull(), cliworld.issues(row)),
            "orgs/o/repos": json.dumps([[{"full_name": "o/r", "archived": False}]]),
        }
        code, out, _ = command(["owner-count", "o", "--repo", "o/r"], table)
        has(out, "Paused for owner: 1")


class TestBug(unittest.TestCase):
    """An input the parser could not read is a ticket for pitboss."""

    def test_it_is_filed_in_pitboss(self) -> None:
        """The ticket names the source and the field."""
        gh = fake(broken=True)
        ambient = ambients.Ambient(shell=lambda line: "", now=lambda: cliworld.NOW)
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

    def test_waiting(self) -> None:
        """A wait says what it waits on."""
        waits = outcomes.Waiting(
            on=Awaited.PULL, until=datetime.timedelta(days=1), brief="b"
        )
        same(waits.on, Awaited.PULL)
        same(ranking.PLACES[None], 3)
        same(machine.ruling_of(s.Mergeable(pr=world_pr())), "")
        assert_that(Verb.MERGE_RELOCK in machine.PRESSURE_HOLDS, equal_to(True))
