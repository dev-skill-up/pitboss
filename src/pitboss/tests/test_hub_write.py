"""A write is its success or failure and nothing is read after it (pitboss#579)."""

import contextlib
import io
import pathlib
import unittest

import pitboss
from pitboss import actions, cli, hub, outcomes, writes
from pitboss.kinds import Action as Verb

from .cliworld import fake
from .doubles import Answering, Table, Writing
from .patterns import has, same

KINDS = list(hub.ROUTES)


def made(do: Verb, gh: Writing) -> outcomes.Outcome:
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


class TestCommandLine(unittest.TestCase):
    """The command says what the write answered."""

    def test_act_prints_the_outcome_and_exits_0(self) -> None:
        """The merge's own answer is Done."""
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["act", "o/r", "3"], fake(), fake())
        same(code, 0)
        has(out.getvalue(), "Done")
