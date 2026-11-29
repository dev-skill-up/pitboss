"""An action runs only on what it takes, and a push only from the PR's own branch."""

import unittest
from collections.abc import Sequence

from hamcrest import assert_that, contains_string, equal_to, instance_of

from pitboss import actions, hub
from pitboss import states as s
from pitboss.states import Action as Verb

from . import world
from .doubles import Git, ran

HEAD = "a" * 40


def write(git: hub.Runner) -> actions.Outcome:
    """Push the PR's branch through a fake ``git``.

    Args:
        git: the fake.

    Returns:
        What the write made of it.
    """
    pr = s.Handle(number=3, head=world.HEAD, branch="branch", node="N", fixes=())
    return actions.run(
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


class TestArguments(unittest.TestCase):
    """Arguments."""

    def test_review_arguments_do_not_belong_to_a_push(self) -> None:
        """A push given a review's arguments writes nothing."""
        pr = s.Handle(  # noqa: SLD801
            number=3, head=HEAD, branch="b", node="N", fixes=()
        )  # noqa: SLD801
        ask = actions.Ask(text="x", plan=s.Grade.CHANGES_NEEDED)  # noqa: SLD801
        out, wrote = ran(Verb.PUSH, s.Rejected(pr=pr, reasons=[]), ask)
        assert_that(
            out,
            equal_to(
                actions.Refused(do=Verb.PUSH, why="PUSH does not take text, plan")
            ),
        )
        assert_that(wrote, equal_to([]))

    def test_a_merge_takes_no_text(self) -> None:
        """A merge given a comment writes nothing."""
        pr = s.Handle(  # noqa: SLD801
            number=3, head=HEAD, branch="b", node="N", fixes=()
        )  # noqa: SLD801
        out, wrote = ran(Verb.MERGE, s.Mergeable(pr=pr), actions.Ask(text="x"))
        assert_that(out, instance_of(actions.Refused))  # noqa: SLD801
        assert_that(wrote, equal_to([]))

    def test_execution_grades_do_not_belong_to_a_ruling(self) -> None:
        """Grades are not a ruling's."""
        pr = s.Handle(  # noqa: SLD801
            number=3, head=HEAD, branch="b", node="N", fixes=()
        )  # noqa: SLD801
        ask = actions.Ask(execution=(s.Grade.APPROVED,))  # noqa: SLD801
        out, _ = ran(Verb.MERGE, s.Mergeable(pr=pr), ask)
        assert_that(out.why, contains_string("execution"))  # type: ignore[union-attr]


class TestPush(unittest.TestCase):
    """Push."""

    def test_pushes_from_the_prs_branch(self) -> None:
        """The branch is the PR's and its head is in the history."""
        git = Git()
        assert_that(write(git), equal_to(actions.Done(do=Verb.PUSH)))
        assert_that(  # noqa: SLD801
            git.calls[-1], equal_to(["push", "origin", "HEAD:branch"])
        )  # noqa: SLD801

    def test_refuses_another_branch(self) -> None:
        """A checkout of main pushes nothing."""
        git = Git(branch="main")
        out = write(git)
        assert_that(out, instance_of(actions.Refused))  # noqa: SLD801
        assert_that(pushed(git.calls), equal_to(False))  # noqa: SLD801

    def test_refuses_a_detached_head(self) -> None:
        """A detached head is no branch."""
        out = write(Git(branch="HEAD"))
        assert_that(out, instance_of(actions.Refused))

    def test_refuses_a_head_off_the_pr(self) -> None:
        """A branch of the same name that does not hold the PR's head."""
        git = Git(base="b" * 40)
        assert_that(write(git), instance_of(actions.Refused))  # noqa: SLD801
        assert_that(pushed(git.calls), equal_to(False))  # noqa: SLD801

    def test_refuses_a_head_it_does_not_have(self) -> None:
        """The PR's head is unknown here."""
        git = Git(base=None)
        assert_that(write(git), instance_of(actions.Refused))  # noqa: SLD801
        assert_that(pushed(git.calls), equal_to(False))  # noqa: SLD801
