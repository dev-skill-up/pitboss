"""A write is its success or failure and nothing is read after it (pitboss#579)."""

import contextlib
import io
import pathlib
import unittest

import pitboss
from pitboss import actions, cli, hub, outcomes, writes
from pitboss.kinds import Action as Verb

from .cliworld import clocked, fake
from pitboss.runner import Runner
from .doubles import Answering, Program, Table
from .patterns import has, same

KINDS = list(hub.ROUTES)


def made(do: Verb, gh: Runner) -> outcomes.Outcome:
    """Write one action, with every field the routes fill, through the edge.

    Args:
        do: the action.
        gh: the runner.

    Returns:
        The outcome.
    """
    number = 0 if do is Verb.FILE_TICKET else 3
    w = actions.Write(
        do=do, number=number, text="t", branch="b", job=88, body="x", label="p1"
    )
    return writes.written(hub.Github(_repo="o/r", _run=gh), w)


class TestOneFunnel(unittest.TestCase):
    """The package changes GitHub in one place."""

    def test_no_other_module_runs_a_program(self) -> None:
        """Only the edge runs ``gh`` or ``git``."""
        root = pathlib.Path(pitboss.__file__).parent
        found = [p.name for p in root.glob("*.py") if "subprocess" in p.read_text()]
        same(found, ["hub.py"])


class TestWritten(unittest.TestCase):
    """Each write kind is one call, and its result is success or failure."""

    def test_each_kind_is_one_write_and_no_read(self) -> None:
        """One call, a write, and a Done."""
        for do in KINDS:
            with self.subTest(do.name):
                gh = Answering(inner=Table())
                found = made(do, gh)
                same(isinstance(found, outcomes.Done) and found.do == do, True)
                same(len(gh.calls), 1)
                same(len(gh.written), 1)

    def test_a_failed_write_raises(self) -> None:
        """The command's own failure is raised, for the command to say once."""
        for do in KINDS:
            with self.subTest(do.name), self.assertRaises(outcomes.Failure):
                made(do, Answering(inner=Table(), raises=True))

    def test_the_answer_is_not_read(self) -> None:
        """A create's answer, whatever it says, makes a Done with no number."""
        gh = Answering(inner=Table(answers={"issues": '{"number": 7}'}))
        same(made(Verb.FILE_TICKET, gh), outcomes.Done(do=Verb.FILE_TICKET))


class TestEmptyAnswer(unittest.TestCase):
    """A write GitHub accepted with an empty body is a Done (pitboss#698).

    Attributes:
        EMPTY: what ``gh`` says of a body it could not parse.
    """

    EMPTY = hub.EMPTY_BODY

    def test_each_kind_is_done_when_gh_cannot_parse_an_empty_body(self) -> None:
        """``gh`` exits 1 with Go's words for a body of nothing: the write was made."""
        for do in KINDS:
            with self.subTest(do.name):
                gh = Program(status=1, message=self.EMPTY)
                found = made(do, gh)
                same(found, outcomes.Done(do=do))

    def test_a_refusal_that_says_so_is_still_failed(self) -> None:
        """An HTTP error is a failure, whatever else it says."""
        for do in KINDS:
            with self.subTest(do.name), self.assertRaises(outcomes.Failure):
                made(do, Program(status=1, message=f"{self.EMPTY} (HTTP 422)"))


class TestCommandLine(unittest.TestCase):
    """The command says what the write answered."""

    def test_act_prints_the_outcome_and_exits_0(self) -> None:
        """The merge's own answer is Done."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["act", "o/r", "3"], fake(), fake(), clocked())
        same(code, 0)
        has(out.getvalue(), "Done")
