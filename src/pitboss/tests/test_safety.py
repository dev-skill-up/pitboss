"""An action runs only on what it takes, and a push only from the PR's own branch."""

import unittest
from collections.abc import Sequence

from pitboss import actions, dispatch, hub, outcomes
from pitboss import states as s
from pitboss import handles
from pitboss.kinds import Action as Verb

from . import world
from .doubles import Git, Recording, mergeable
from . import patterns as pat
from .patterns import approving, has, typed, plan_changes, pushed_branch, same

HEAD = "a" * 40


def write(git: hub.Runner) -> actions.Outcome:
    """Push the PR's branch through a fake ``git``.

    Args:
        git: the fake.

    Returns:
        What the write made of it.
    """
    pr = handles.Handle(number=3, head=world.HEAD, branch="branch", fixes=())
    return dispatch.run(
        Verb.PUSH, s.Rejected(pr=pr, reasons=[]), actions.Ask(), hub.Git(_run=git)
    )


def pushed(calls: Sequence[Sequence[str]]) -> bool:
    """Say whether git was asked to push.

    Args:
        calls: what git was asked.

    Returns:
        Whether a push was asked for.
    """
    return any("push" in c for c in calls)


def pull_handle() -> handles.Handle:
    """A PR whose head is the one the git double holds.

    Returns:
        The handle.
    """
    return handles.Handle(number=3, head=HEAD, branch="b", fixes=())


def refused(git: Recording) -> None:
    """Assert that a push through a git double is refused and pushes nothing.

    Args:
        git: the double.
    """
    typed(write(git), outcomes.Refused)
    same(pushed(git.calls), False)


class TestArguments(unittest.TestCase):
    """Arguments."""

    def test_review_arguments_do_not_belong_to_a_push(self) -> None:
        """A push given a review's arguments writes nothing."""
        state = s.Rejected(pr=pull_handle(), reasons=[])
        out, wrote = pat.ran(Verb.PUSH, state, plan_changes("x"))
        why = "PUSH does not take text, plan"
        same(out, outcomes.Refused(do=Verb.PUSH, why=why))
        same(wrote, [])

    def test_a_merge_takes_no_text(self) -> None:
        """A merge given a comment writes nothing."""
        out, wrote = pat.ran(
            Verb.MERGE, mergeable(pull_handle()), actions.Ask(text="x")
        )
        typed(out, outcomes.Refused)
        same(wrote, [])

    def test_execution_grades_do_not_belong_to_a_ruling(self) -> None:
        """Grades are not a ruling's."""
        ask = approving()
        out, _ = pat.ran(Verb.MERGE, mergeable(pull_handle()), ask)
        assert isinstance(out, outcomes.Refused)
        has(out.why, "execution")


class TestPush(unittest.TestCase):
    """Push."""

    def test_pushes_from_the_prs_branch(self) -> None:
        """The branch is the PR's and its head is in the history."""
        git = Git()
        same(write(git), actions.Done(do=Verb.PUSH))
        pushed_branch(git)

    def test_refuses_another_branch(self) -> None:
        """A checkout of main pushes nothing."""
        refused(Git(branch="main"))

    def test_refuses_a_detached_head(self) -> None:
        """A detached head is no branch."""
        refused(Git(branch="HEAD"))

    def test_refuses_a_head_off_the_pr(self) -> None:
        """A branch of the same name that does not hold the PR's head."""
        refused(Git(base="b" * 40))

    def test_refuses_a_head_it_does_not_have(self) -> None:
        """The PR's head is unknown here."""
        refused(Git(base=None))
