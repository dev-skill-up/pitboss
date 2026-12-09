"""Runner pressure is a state read from the runs of the repository, and a rule."""

import contextlib
import datetime
import io
import unittest
from collections.abc import Mapping, Sequence

from hamcrest import assert_that, contains_string, starts_with

import pitboss.arguments as arguments
import pitboss.numbered as numbered
import pitboss.pressure_states as ps
import pitboss.ticket_states as ticket_states
from pitboss import ambients, briefs, cli, kinds, machine, pressure, runners
from pitboss.kinds import Action as Verb, Source, Tag, Unparseable

from . import world
from . import workflow_answers
from .cliworld import fake, run
from .doubles import Git, Recording, Writing
from .patterns import same
from .rulings import waits_on
from .workflow_answers import HOURS, NOW, OLDEST, jobs, rows, runs_asked

FORM = world.form("U")
NEEDS = ticket_states.TicketNeedsPr(number=8, form=FORM)
PRESSED = ticket_states.TicketPressed(number=8, form=FORM)
OTHERS: Sequence[ticket_states.TicketState] = [
    ticket_states.TicketHasPr(number=7, pull=3),
    ticket_states.TicketConditional(number=5, conditions=["x"]),
]
WORDS = ("no worker", "start no", "hold a worker", "do not start")
EMPTY = ps.Backlog(runs=1, running=0, oldest_age=datetime.timedelta(0))
THE_STATES: Sequence[ps.Pressure] = [ps.Queue(jobs=1), EMPTY]
USAGE = arguments.command_line(cli.REPO_COMMANDS.keys())
BAD = Unparseable(number=0, source=Source.RUNNERS, field="x", value="")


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


def commanded(
    answers: Mapping[str, str], *argv: str, now: datetime.datetime = NOW
) -> tuple[int, str, Writing]:
    """Run a command whose ``gh`` answers the runs from the answers.

    Args:
        answers: the answers for the runs, by path.
        *argv: the command line.
        now: the time, ``NOW`` unless given.

    Returns:
        The exit status, what it printed and the ``gh``.
    """
    at = ambients.Ambient(shell=lambda text: "", now=lambda: now)
    call = fake(runs=answers)
    code, out = run(lambda args, gh, git: cli.main(args, gh, git, at), *argv, call=call)
    return code, out, call


def next_of(
    answers: Mapping[str, str], *argv: str, now: datetime.datetime = NOW
) -> str:
    """Run ``next`` on a repository whose runs are the answers.

    Args:
        answers: the answers for the runs, by path.
        *argv: more arguments.
        now: the time, ``NOW`` unless given.

    Returns:
        What it printed.
    """
    return commanded(answers, "next", "o/r", *argv, now=now)[1]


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

    def test_the_machine_only_waits_for_it(self) -> None:
        """No PR is opened for it while the runners are under pressure."""
        waits_on(PRESSED, kinds.Awaited.RUNNERS)
        same(machine.next_rule(NEEDS).do, Verb.PR_CREATE)
        same(PRESSED.tag, Tag.TICKET_PRESSED)
        same(numbered.number_of(PRESSED), 8)

    def test_the_brief_starts_a_worker_and_holds_the_pr(self) -> None:
        """The brief names the work to start and what is held."""
        said = briefs.brief(PRESSED)
        assert_that(said, contains_string("start a worker on U"))
        assert_that(said, contains_string("held by runner pressure"))

    def test_no_text_of_the_command_line_says_to_start_no_worker(self) -> None:
        """The usage of every command holds none of the words."""
        text = USAGE.format_help().lower()
        for words in WORDS:
            same(words in text, False)


class TestRule(unittest.TestCase):
    """The one rule that says which states of the runners hold the writes."""

    def test_each_state_of_the_runners_waits(self) -> None:
        """Pressure waits for a runner, and each state has a tag; clear is no state."""
        for each in THE_STATES:
            waits_on(each, kinds.Awaited.RUNNERS)
        same(
            [x.tag for x in THE_STATES],
            [t for t in Tag if t.name.startswith("PRESSURE")],
        )

    def test_a_queue_and_a_backlog_hold_and_clear_does_not(self) -> None:
        """The rule is the table, read by the tag."""
        held = [machine.presses(x) for x in [None, *THE_STATES, BAD]]
        same(held, [False, True, True, False])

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
        assert_that(first_line(out), starts_with("WAIT: runner pressure: "))
        assert_that(first_line(out), contains_string("Backlog(97, 0, 2h31m)"))
        same(
            runners.read(fake(runs=BACKLOG), "o/r", NOW),
            runners.Reading(pressure=ps.Backlog(runs=97, running=0, oldest_age=HOURS)),
        )

    def test_a_backlog_holds_the_merge_and_the_pr(self) -> None:
        """A backlog holds as a queue does."""
        out = next_of(BACKLOG)
        assert_that(out, contains_string("PR #3: merge is held by runner pressure"))
        assert_that(out, contains_string("start a worker on U"))

    def test_what_nothing_waits_for_is_clear_and_holds_nothing(self) -> None:
        """A free runner, no run, or a queue that is running: no line, nothing held."""
        for name, answers in CLEAR.items():
            with self.subTest(name):
                out = next_of(answers)
                same("runner pressure" in out, False)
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
        same(runners.read(fake(runs=QUEUE), "o/r", NOW).pressure, ps.Queue(jobs=3))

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


class TestNeverStartedLine(unittest.TestCase):
    """The run GitHub never started (pitboss#600) is a line that holds nothing."""

    def test_the_runners_are_clear_and_the_run_is_its_own_line(self) -> None:
        """Run 46930144052 is reported after the runners, and nothing is held."""
        out = next_of(workflow_answers.REAL_DEAD, now=workflow_answers.DEAD_AT)
        lines = out.splitlines()
        assert_that(lines[0], starts_with("WAIT: run 46930144052 (check) of 17ecd97"))
        assert_that(lines[0], contains_string("never started"))
        assert_that(lines[0], contains_string("push a new head or cancel it"))
        assert_that(out, contains_string("PR #3: merge"))
        same("held by" in out, False)


# One queued run of another event, none in progress, no merge queue run
# (bats-lang/quire#1353): a count of merge queue jobs finds none of it.
ONE_PUSH = {
    "status=queued": rows((5, "push", OLDEST)),
    "status=in_progress": rows(),
}


def pressure_of(
    answers: Mapping[str, str], *repos: str
) -> tuple[int, str, Sequence[Sequence[str]]]:
    """Run ``pressure`` on repositories whose runs are the answers.

    Args:
        answers: the answers for the runs, by path.
        *repos: the repositories.

    Returns:
        The exit status, what it printed and what was written to GitHub.
    """
    code, out, call = commanded(answers, "pressure", *repos)
    return code, out, call.written


class TestPressureCommand(unittest.TestCase):
    """``pressure`` says the state of the runners alone, with an exit status."""

    def test_one_queued_push_run_is_a_backlog_where_queue_jobs_are_none(self) -> None:
        """The run is Backlog(1, 0, 2h31m), exit 1; no merge queue run is there."""
        code, out, written = pressure_of(ONE_PUSH, "o/r")
        same(code, 1)
        same(
            out,
            "o/r: WAIT: runner pressure: Backlog(1, 0, 2h31m): push, PR, merge and "
            "re-run are held\n",
        )
        same(runners.merge_group_ids([ONE_PUSH["status=queued"], rows()]), [])
        same(written, [])

    def test_the_line_is_the_one_next_prints(self) -> None:
        """Each state that holds is said in the words of the first line of ``next``."""
        for answers in (ONE_PUSH, BACKLOG, QUEUE):
            with self.subTest(first_line(next_of(answers))):
                out = pressure_of(answers, "o/r")[1]
                same(out, f"o/r: {first_line(next_of(answers))}\n")

    def test_clear_is_said_and_exits_0(self) -> None:
        """What nothing waits for is Clear, and nothing is held."""
        for name, answers in CLEAR.items():
            with self.subTest(name):
                same(
                    pressure_of(answers, "o/r")[:2],
                    (0, "o/r: runner pressure: Clear: nothing waits for a runner\n"),
                )

    def test_what_cannot_be_read_is_said_and_holds_nothing(self) -> None:
        """An answer that is no runs is Unparseable, which holds no push: exit 0."""
        for name, answers in UNREADABLE.items():
            with self.subTest(name):
                code, out, _ = pressure_of(answers, "o/r")
                same(code, 0)
                assert_that(out, starts_with("o/r: FILE_BUG: #0: fix the parsing"))

    def test_each_repository_is_a_line_and_one_that_holds_exits_1(self) -> None:
        """A clear repository and one with a queue: two lines, in order, exit 1."""
        queued = {
            "b/q/actions/runs?status=queued": QUEUE["status=queued"],
            "b/q/actions/runs?status=in_progress": QUEUE["status=in_progress"],
            "b/q/actions/runs/11/jobs": QUEUE["runs/11/jobs"],
            "b/q/actions/runs/12/jobs": QUEUE["runs/12/jobs"],
        }
        code, out, written = pressure_of(queued, "a/c", "b/q")
        same(code, 1)
        same(
            out.splitlines(),
            [
                "a/c: runner pressure: Clear: nothing waits for a runner",
                "b/q: WAIT: runner pressure: Queue(3): push, PR, merge and re-run "
                "are held",
            ],
        )
        same(written, [])

    def test_only_the_runs_are_read(self) -> None:
        """No PR, ticket or comment is asked for: the runners alone."""
        call = commanded({}, "pressure", "o/r")[2]
        same(runs_asked(call), call.calls)

    def test_a_repository_is_needed(self) -> None:
        """With no repository there is nothing to read: a usage error, exit 2."""
        err = io.StringIO()
        with contextlib.ExitStack() as stack:
            stack.enter_context(contextlib.redirect_stderr(err))
            ended = stack.enter_context(self.assertRaises(SystemExit))
            USAGE.parse_args(["pressure"])
        same((ended.exception.code, "REPO" in err.getvalue()), (2, True))
