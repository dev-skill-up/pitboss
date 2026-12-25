"""A Dependabot PR's run gets no Actions secrets: the checks run again as a person."""

import dataclasses
import json
import unittest
from collections.abc import Mapping

from pitboss import actions, briefs, cli, learn, parse
from pitboss import states as s
from pitboss.handles import Note
from pitboss.kinds import Action as Verb, Tag

from . import noted, world
from . import patterns as pat
from .cliworld import one_issue, run_next
from .doubles import Answering, Table
from .doubles import PR
from .patterns import has, next_is, same

LINE = "No KEYSTORE_BASE64 secret, and require-signed is set"
DEPENDABOT: Mapping[str, object] = {"user": {"login": "dependabot[bot]"}}


ANNOTATED = json.dumps([[dict(message=m) for m in ("Process completed.", LINE)]])
LOG_88 = "the log at repos/o/r/actions/jobs/88/logs"
# The note of a failed check run of o/r (keyword: before-tree).
NOTED = Note(check="canonical-files", text=ANNOTATED, repo="o/r")
# The same of a job of Actions, job 88, on its first attempt.
NOTED_88 = dataclasses.replace(
    NOTED, job=noted.FIRST, log=LOG_88, workflows=noted.FILES
)
FAILED_LOG = json.dumps([{"text": f"##[error]{LINE}\n"}])


def logs(path: str) -> str:
    """Answer the log of a job by its path.

    Args:
        path: the path.

    Returns:
        The answer.
    """
    return f"the log at {path}"


OTHER = json.dumps([[dict(message="Process completed with exit code 1.")]])


def of(
    who: Mapping[str, object], said: str, gates: parse.Gates = parse.Gates()
) -> object:
    """Parse a PR whose one check failed.

    Args:
        who: the PR's own fields.
        said: the annotations of the failed check run.
        gates: holds and pressure.

    Returns:
        The state.
    """
    note = Note(
        check="canonical-files",
        text=said,
        job=noted.FIRST,
        log=FAILED_LOG,
        repo="o/r",
        workflows=noted.FILES,
    )
    texts = world.pull_texts(checks=world.failed(), **who)
    failed = dataclasses.replace(texts.failed, notes=[note])
    return parse.pull(dataclasses.replace(texts, failed=failed), "o/r", 3, gates)


class TestNoSecrets(unittest.TestCase):
    """The failure of a Dependabot run for a secret it is not given."""

    def test_the_next_step_is_to_dispatch_check_as_a_person(self) -> None:
        """The failing line names the secret, and the machine dispatches."""
        found = of(DEPENDABOT, ANNOTATED)
        assert isinstance(found, s.Plain)
        same(found.tag, Tag.NO_SECRETS)
        next_is(found, Verb.DISPATCH)
        has(briefs.brief(found), "run check.yml as a person on branch")

    def test_the_dispatch_is_of_the_branch(self) -> None:
        """The write is the dispatch of check.yml on the PR's branch."""
        wrote = pat.ran(Verb.DISPATCH, s.NoSecrets(pr=PR))[1]
        same(wrote, [actions.Write(do=Verb.DISPATCH, branch=PR.branch)])

    def test_a_person_s_pull_request_is_a_check_to_fix(self) -> None:
        """The same line on another author's PR is a failure to fix."""
        found = of({}, ANNOTATED)
        assert isinstance(found, s.CheckRed)

    def test_another_failure_of_dependabot_is_a_check_to_fix(self) -> None:
        """A Dependabot PR that fails for another line is not helped by a dispatch."""
        found = of(DEPENDABOT, OTHER)
        assert isinstance(found, s.CheckRed)

    def test_pressure_and_a_hold_hold_the_dispatch(self) -> None:
        """Under runner pressure or a hold the dispatch waits."""
        for gates in (parse.Gates(pressure=True), parse.Gates(hold=True)):
            with self.subTest(gates):
                found = of(DEPENDABOT, ANNOTATED, gates=gates)
                assert isinstance(found, s.Held)
                same(found.waiting, "dispatch")

    def test_the_edge_reads_the_annotations_of_each_failed_check(self) -> None:
        """The note of a failed check is its annotations, its job (job 88) and its log.

        A green check has none; a failed run with no job of Actions has no job.
        """
        answers = {"/check-runs/1/annotations": ANNOTATED, **noted.READABLE}

        def get(path: str) -> str:
            """Answer the annotations and the job of the one failed check run.

            Args:
                path: the path.

            Returns:
                The answer.
            """
            return next((v for k, v in answers.items() if k in path), "[]")

        same(
            learn.notes(get, logs, "o/r", world.failed()),
            [NOTED_88],
        )
        same(
            learn.notes(get, logs, "o/r", world.failed(None)),
            [NOTED],
        )
        same(learn.notes(get, logs, "o/r", world.checks(*world.GREEN)), [])

    def test_checks_that_cannot_be_read_have_no_notes(self) -> None:
        """An answer that is not check runs says nothing."""
        same(learn.notes(lambda path: "[]", logs, "o/r", "not json"), [])

    def test_next_prints_the_dispatch_for_the_failing_line(self) -> None:
        """The command line shows the dispatch of check.yml, from the log line."""
        pull = world.pull(**DEPENDABOT)
        rows = [
            ("pulls?state=open", '[[{"number": 3}]]'),
            ("pulls/3/files", world.files("a")),
            ("issues/3/comments", world.comments()),
            ("check-runs/1/annotations", ANNOTATED),
            ("check-runs", world.failed(None)),
            ("issues/7", one_issue(7, "T", "x")),
            ("pulls/3", pull),
        ]
        answers = dict(rows)
        call = Answering(inner=Table(answers=answers))
        code, out = run_next(cli.main, call)
        same(code, 0)
        has(out, "run check.yml as a person on branch")
        has(out, "DISPATCH")
