"""Runner pressure is a state read from the runs of the repository, and a rule."""

import contextlib
import datetime
import io
import json
import unittest
from collections.abc import Mapping, Sequence

from hamcrest import assert_that, contains_string, starts_with

import pitboss.arguments as arguments
import pitboss.census as census
import pitboss.pressure_states as ps
import pitboss.ticket_states as ticket_states
from pitboss import ambients, briefs, cli, machine, pressure, runners
from pitboss.kinds import Action as Verb, Source, Tag, Unparseable

from . import world
from .cliworld import fake, run
from .doubles import Git, Recording
from .patterns import same

FORM = world.form("U")
NEEDS = ticket_states.TicketNeedsPr(number=8, form=FORM)
PRESSED = ticket_states.TicketPressed(number=8, form=FORM)
OTHERS: Sequence[ticket_states.TicketState] = [
    ticket_states.TicketHasPr(number=7, pull=3),
    ticket_states.TicketClosed(number=9),
    ticket_states.TicketConditional(number=5, conditions=["x"]),
]
WORDS = ("no worker", "start no", "hold a worker", "do not start")
NOW = datetime.datetime(2026, 11, 30, 23, 14, tzinfo=datetime.timezone.utc)
OLDEST = "2026-11-30T20:43:00Z"
HOURS = datetime.timedelta(hours=2, minutes=31)
COMMANDS: Mapping[str, Sequence[str]] = {
    "next": ["next", "o/r", "--pressure"],
    "next with a hold": ["next", "o/r", "--pressure", "--hold"],
    "act-ticket": ["act-ticket", "o/r", "8", "--pressure"],
}
EMPTY = ps.Backlog(runs=1, running=0, oldest_age=datetime.timedelta(0))
THE_STATES: Sequence[ps.Pressure] = [ps.Clear(), ps.Queue(jobs=1), EMPTY, ps.Told()]
BAD = Unparseable(number=0, source=Source.RUNNERS, field="x", value="")


def page(name: str, found: Sequence[Mapping[str, object]]) -> str:
    """The answer for some rows, as ``gh api --paginate --slurp`` gives one page.

    Args:
        name: what the page holds, ``workflow_runs`` or ``jobs``.
        found: the rows.

    Returns:
        The answer.
    """
    return json.dumps([{"total_count": len(found), name: found}])


def rows(*each: tuple[int, str, str]) -> str:
    """The answer for some workflow runs.

    Args:
        *each: the id, the event and the time each was created.

    Returns:
        The answer.
    """
    return page(
        "workflow_runs", [{"id": i, "event": e, "created_at": c} for i, e, c in each]
    )


def jobs(*statuses: str) -> str:
    """The answer for the jobs of a run.

    Args:
        *statuses: the status of each job.

    Returns:
        The answer.
    """
    return page("jobs", [{"id": n, "status": x} for n, x in enumerate(statuses)])


BACKLOG = {
    "status=queued": rows(*[(n, "issues", OLDEST) for n in range(97)]),
    "status=in_progress": rows(),
}
QUEUE = {
    "status=queued": rows((11, "merge_group", OLDEST), (5, "push", OLDEST)),
    "status=in_progress": rows((12, "merge_group", OLDEST)),
    "runs/11/jobs": jobs("queued", "queued", "in_progress"),
    "runs/12/jobs": jobs("queued", "completed"),
}
CLEAR: Mapping[str, Mapping[str, str]] = {
    "no run at all": {},
    "a run is in progress": {
        **BACKLOG,
        "status=in_progress": rows((1, "push", OLDEST)),
    },
    "a queue run whose jobs are running": {
        "status=queued": rows((11, "merge_group", OLDEST)),
        "runs/11/jobs": jobs("in_progress", "completed"),
    },
}
UNREADABLE: Mapping[str, Mapping[str, str]] = {
    "runs that are no runs": {"status=queued": "x"},
    "a run with no time": {"status=queued": rows((1, "push", "yesterday"))},
    "jobs that are no jobs": {
        "status=queued": rows((11, "merge_group", OLDEST)),
        "runs/11/jobs": "x",
    },
}


def first_line(out: str) -> str:
    """Take the first line a command printed.

    Args:
        out: what it printed.

    Returns:
        The first line.
    """
    return out.splitlines()[0]


def runs_asked(call: Recording) -> Sequence[Sequence[str]]:
    """Take the calls that asked for workflow runs.

    Args:
        call: what the commands ran.

    Returns:
        Those calls.
    """
    return [c for c in call.calls if "actions/runs" in c[-1]]


def next_of(answers: Mapping[str, str], *argv: str) -> str:
    """Run ``next`` on a repository whose runs are the answers, at ``NOW``.

    Args:
        answers: the answers for the runs, by path.
        *argv: more arguments.

    Returns:
        What it printed.
    """
    at = ambients.Ambient(shell=lambda text: "", now=lambda: NOW)
    return run(
        lambda args, gh, git: cli.main(args, gh, git, at),
        "next",
        "o/r",
        *argv,
        call=fake(runs=answers),
    )[1]


def acted(
    answers: Mapping[str, str],
) -> tuple[int, str, Recording, Sequence[Sequence[str]]]:
    """Run ``act`` on a PR whose Execution was rejected, so it is to be pushed.

    Args:
        answers: the answers for the runs, by path.

    Returns:
        The exit status, what it printed, the ``git`` and what was written to GitHub.
    """
    thread = (world.PLAN_OK, world.review(execution="changes needed"))
    call, git = fake(thread=thread, runs=answers), Git()
    code, out = run(cli.main, "act", "o/r", "3", call=call, git=git)
    return code, out, git, call.written


class TestPressure(unittest.TestCase):
    """Pressure."""

    def test_a_ticket_that_needs_a_pr_is_one_to_start(self) -> None:
        """Under pressure it becomes the state whose PR is held, and only it."""
        same(pressure.GATE[True](NEEDS), PRESSED)
        same([pressure.GATE[True](x) for x in OTHERS], OTHERS)
        same(pressure.GATE[False](NEEDS), NEEDS)

    def test_the_machine_only_reports_it(self) -> None:
        """No PR is opened for it while the runners are under pressure."""
        same(machine.next_rule(PRESSED).do, Verb.REPORT)
        same(machine.next_rule(NEEDS).do, Verb.PR_CREATE)
        same(PRESSED.tag, Tag.TICKET_PRESSED)
        same(census.number_of(PRESSED), 8)

    def test_the_brief_starts_a_worker_and_holds_the_pr(self) -> None:
        """The brief names the work to start and what is held."""
        said = briefs.brief(PRESSED)
        assert_that(said, contains_string("start a worker on U"))
        assert_that(said, contains_string("held by runner pressure"))

    def test_no_text_of_the_command_line_says_to_start_no_worker(self) -> None:
        """The usage of every command holds none of the words."""
        text = arguments.command_line(cli.REPO_COMMANDS.keys()).format_help().lower()
        for words in WORDS:
            same(words in text, False)


class TestRule(unittest.TestCase):
    """The one rule that says which states of the runners hold the writes."""

    def test_each_state_of_the_runners_is_reported(self) -> None:
        """The runners are only reported; every state has a rule and a tag."""
        for each in THE_STATES:
            same(machine.next_rule(each).do, Verb.REPORT)
        same(
            [x.tag for x in THE_STATES],
            [t for t in Tag if t.name.startswith("PRESSURE")],
        )

    def test_a_queue_a_backlog_and_a_told_hold_and_clear_does_not(self) -> None:
        """The rule is the table, read by the tag."""
        held = [machine.presses(x) for x in [*THE_STATES, BAD]]
        same(held, [False, True, True, True, False])

    def test_what_is_held(self) -> None:
        """The push, the PR, the merge and the re-run are held."""
        wanted = {Verb.PUSH, Verb.PR_CREATE, Verb.MERGE, Verb.RERUN}
        same(wanted <= machine.PRESSURE_HOLDS, True)

    def test_the_age_is_hours_and_minutes(self) -> None:
        """A wait is said in whole hours and minutes."""
        waits = [datetime.timedelta(minutes=m, seconds=59) for m in (0, 5, 151)]
        same([briefs.aged(w) for w in waits], ["0h00m", "0h05m", "2h31m"])


class TestRead(unittest.TestCase):
    """The state is read from the runs of the repository."""

    def test_a_backlog_of_other_events_with_none_running(self) -> None:
        """97 queued, 0 in progress, none of a merge queue: a Backlog."""
        out = next_of(BACKLOG)
        assert_that(first_line(out), starts_with("REPORT: runner pressure: "))
        assert_that(first_line(out), contains_string("Backlog(97, 0, 2h31m)"))
        same(
            runners.read(fake(runs=BACKLOG), "o/r", NOW),
            ps.Backlog(runs=97, running=0, oldest_age=HOURS),
        )

    def test_a_backlog_holds_the_merge_and_the_pr(self) -> None:
        """A backlog holds as a queue does."""
        out = next_of(BACKLOG)
        assert_that(out, contains_string("PR #3: merge is held by runner pressure"))
        assert_that(out, contains_string("start a worker on U"))

    def test_what_nothing_waits_for_is_clear_and_holds_nothing(self) -> None:
        """A free runner, no run, or a queue that is running: Clear."""
        for name, answers in CLEAR.items():
            with self.subTest(name):
                out = next_of(answers)
                same(first_line(out), "REPORT: runner pressure: Clear")
                assert_that(out, contains_string("PR #3: merge"))
                same("held by" in out, False)

    def test_what_cannot_be_read_is_said_as_such_and_holds_nothing(self) -> None:
        """An answer that is no runs is Unparseable, and held for no one."""
        for name, answers in UNREADABLE.items():
            with self.subTest(name):
                out = next_of(answers)
                assert_that(first_line(out), contains_string("fix the parsing issue"))
                assert_that(first_line(out), contains_string("RUNNERS"))
                same("held by" in out, False)

    def test_one_item_is_asked_for_and_the_runners_are_not_a_line(self) -> None:
        """A number names a PR or a ticket, and only its line is printed."""
        out = run(cli.main, "next", "o/r", "3", call=fake(runs=BACKLOG))[1]
        same(out.strip().count("\n"), 0)
        assert_that(out, contains_string("held by runner pressure"))

    def test_every_page_of_the_queued_and_the_running_runs_is_read(self) -> None:
        """The runs are asked in pages of a hundred, all pages."""
        call = fake()
        run(cli.main, "next", "o/r", call=call)
        asked = runs_asked(call)
        same(
            [c[-1] for c in asked],
            [
                "repos/o/r/actions/runs?status=queued&per_page=100",
                "repos/o/r/actions/runs?status=in_progress&per_page=100",
            ],
        )
        same({tuple(c[:3]) for c in asked}, {("api", "--paginate", "--slurp")})

    def test_the_clock_is_utc(self) -> None:
        """The time is aware, so an age can be taken from a time GitHub writes."""
        same(ambients.clock().utcoffset(), datetime.timedelta(0))


class TestQueue(unittest.TestCase):
    """A merge queue with a queued job holds the writes and starts no PR."""

    def test_the_jobs_of_the_queue_runs_are_counted(self) -> None:
        """Queued jobs of queued and of running merge queue runs: Queue(3)."""
        assert_that(first_line(next_of(QUEUE)), contains_string("Queue(3)"))
        same(runners.read(fake(runs=QUEUE), "o/r", NOW), ps.Queue(jobs=3))

    def test_the_lines_hold_the_merge_and_the_pr_and_start_nothing(self) -> None:
        """The merge is held, the ticket is a worker to start, no PR is opened."""
        out = next_of(QUEUE)
        assert_that(out, contains_string("PR #3: merge is held by runner pressure"))
        assert_that(out, contains_string("start a worker on U"))
        for verb in ("PR_CREATE", "MERGE", "PUSH", "RERUN"):
            same([x for x in out.splitlines() if x.startswith(verb)], [])

    def test_act_refuses_a_push_and_writes_nothing(self) -> None:
        """A push is held while the queue waits for runners."""
        code, out, git, written = acted(QUEUE)
        same(code, 1)
        assert_that(out, contains_string("Refused"))
        assert_that(out, contains_string("Queue(3)"))
        same((git.calls, written), ([], []))

    def test_act_pushes_when_nothing_waits(self) -> None:
        """The same PR is pushed when the runners are clear."""
        code, _, git, _ = acted({})
        same(code, 0)
        same(any("push" in c for c in git.calls), True)


class TestFlag(unittest.TestCase):
    """``--pressure`` is deprecated and still works: it is the state ``Told``."""

    def test_the_flag_is_the_state_told_and_reads_no_runs(self) -> None:
        """The runs are not asked, and the line says it is the caller's word."""
        call = fake()
        _, out = run(cli.main, "next", "o/r", "--pressure", call=call)
        assert_that(first_line(out), contains_string("Told"))
        same(runs_asked(call), [])

    def test_the_commands_start_a_worker_and_hold_the_rest(self) -> None:
        """A free slot gets a ticket, a merge gets the hold, and no PR is made."""
        for name, argv in COMMANDS.items():
            with self.subTest(name):
                table = fake()
                code, out = run(cli.main, *argv, call=table)
                same(code, 0)
                assert_that(out, contains_string("start a worker on U"))
                same([c for c in table.calls if "POST" in c or "PUT" in c], [])
                for words in WORDS:
                    same(words in out.lower(), False)

    def test_the_merge_is_held_and_the_ticket_is_not(self) -> None:
        """The PR of the merge is held; the next ticket is still named."""
        _, out = run(cli.main, "next", "o/r", "--pressure", call=fake())
        assert_that(out, contains_string("PR #3: merge is held by runner pressure"))

    def test_the_flag_is_marked_deprecated(self) -> None:
        """The usage says so and names the ticket that removes it."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit):
            cli.main(["next", "--help"])
        said = " ".join(out.getvalue().split())
        assert_that(said, contains_string("deprecated (removal: #577)"))
