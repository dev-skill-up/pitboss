"""Every write GitHub is asked for is read back from GitHub (pitboss#531)."""

import contextlib
import io
import pathlib
import unittest
from collections.abc import Callable, Mapping

import pitboss
from pitboss import actions, cli, hub, outcomes, probes, writes
from pitboss.kinds import Action as Verb

from .cliworld import fake
from .doubles import Landing, Table, Writing, fail
from .patterns import has, same

KINDS = list(hub.ROUTES)
NOT_WRITTEN = set(Verb) - set(KINDS)

Check = Callable[[Verb, outcomes.Outcome], bool]


def done(do: Verb, found: outcomes.Outcome) -> bool:
    """Say whether the outcome is that the write was made.

    Args:
        do: the action.
        found: the outcome.

    Returns:
        Whether it is ``Done``.
    """
    return isinstance(found, outcomes.Done) and found.do == do


def not_landed(do: Verb, found: outcomes.Outcome) -> bool:
    """Say whether the outcome is that GitHub does not show the write.

    Args:
        do: the action.
        found: the outcome.

    Returns:
        Whether it is ``NotLanded`` of the action.
    """
    return isinstance(found, outcomes.NotLanded) and found.do == do


def failed(do: Verb, found: outcomes.Outcome) -> bool:
    """Say whether the outcome is the command's own failure.

    Args:
        do: the action.
        found: the outcome.

    Returns:
        Whether it is the 504 of the double.
    """
    return found == outcomes.Failed(do=do, status=1, message="HTTP 504")


# What GitHub shows and whether the command raised, and what the outcome must be.
SCENARIOS: Mapping[str, tuple[bool, bool, Check]] = {
    "shown": (True, False, done),
    "raised and shown": (True, True, done),
    "returned and not shown": (False, False, not_landed),
    "raised and not shown": (False, True, failed),
}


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

    def test_every_route_has_a_read_back_and_no_other_does(self) -> None:
        """A write kind with a route is read back, and the other way round."""
        same(set(probes.PROBES), set(hub.ROUTES))

    def test_no_other_module_runs_a_program(self) -> None:
        """Only the edge runs ``gh`` or ``git``."""
        root = pathlib.Path(pitboss.__file__).parent
        found = [p.name for p in root.glob("*.py") if "subprocess" in p.read_text()]
        same(found, ["hub.py"])


class TestLanded(unittest.TestCase):
    """What each write kind does with what GitHub shows."""

    def test_each_kind_follows_what_github_shows(self) -> None:
        """Shown is done; raised and shown is done once; the rest are not."""
        for name, (lands, raises, check) in SCENARIOS.items():
            for do in KINDS:
                with self.subTest(name, do=do.name):
                    gh = Landing(inner=Table(), lands=lands, raises=raises)
                    # A create that raised has no number to read: it is not shown.
                    lost = name == "raised and shown" and do is Verb.FILE_TICKET
                    same((failed if lost else check)(do, made(do, gh)), True)
                    same(len(gh.written), 1)

    def test_the_same_comment_twice_is_two_comments(self) -> None:
        """A second comment of the same words is shown by the count rising."""
        gh = Landing(inner=Table())
        found = [made(Verb.RERUN, gh), made(Verb.RERUN, gh)]
        same(found, [outcomes.Done(do=Verb.RERUN)] * 2)

    def test_a_write_with_no_read_back_is_refused_unwritten(self) -> None:
        """No route or no reading: nothing is sent."""
        for do in NOT_WRITTEN:
            with self.subTest(do.name):
                gh = Landing(inner=Table())
                same(isinstance(made(do, gh), outcomes.Refused), True)
                same(gh.calls, [])

    def test_a_branch_that_cannot_be_read_is_not_gone(self) -> None:
        """A failure that is not a 404 does not show the branch deleted."""

        w = actions.Write(do=Verb.DELETE_BRANCH, branch="b")
        same(probes.branch_gone(lambda args: fail(1, "HTTP 500"), "o/r", w), 0)


class TestCommandLine(unittest.TestCase):
    """A write that is not shown ends the command with status 2."""

    def test_act_says_not_landed_on_standard_error_and_exits_2(self) -> None:
        """The merge returned and GitHub shows no merge."""
        err = io.StringIO()
        out = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(out):
            code = cli.main(["act", "o/r", "3"], fake(lands=False), fake())
        same((code, "NOT LANDED" in err.getvalue()), (2, True))
        has(out.getvalue(), "NotLanded")

    def test_a_landed_write_keeps_its_status(self) -> None:
        """Landed, the status is the outcome's own."""
        same(outcomes.exited(outcomes.Done(do=Verb.MERGE), 1), 1)
