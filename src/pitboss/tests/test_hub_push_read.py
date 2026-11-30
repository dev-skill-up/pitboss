"""A push is followed by a read of the remote (pitboss#531)."""

import unittest

from pitboss import actions, hub, outcomes
from pitboss.kinds import Action as Verb

from .doubles import HEAD, Git, Recording, fail
from .patterns import same

PR_BRANCH = "branch"


def push(git: Recording) -> None:
    """Push the PR's head through the edge.

    Args:
        git: the double.
    """
    write = actions.Write(do=Verb.PUSH, number=3, branch=PR_BRANCH, head=HEAD)
    hub.Git(_run=git).write(write)


class TestPushRead(unittest.TestCase):
    """The remote says where the branch is."""

    def test_the_remote_is_read_after_the_push(self) -> None:
        """Push, then ls-remote."""
        git = Git()
        push(git)
        same([c[0] for c in git.calls][-2:], ["push", "ls-remote"])
        same(git.calls[-1], ["ls-remote", "origin", f"refs/heads/{PR_BRANCH}"])

    def test_a_push_the_remote_does_not_show_is_unlanded(self) -> None:
        """The push returned and the remote shows another commit, or none."""
        for remote in ("c" * 40, ""):
            with self.subTest(remote=remote), self.assertRaises(outcomes.Unlanded):
                push(Git(remote=remote))

    def test_a_push_that_raised_is_judged_by_the_remote(self) -> None:
        """The push raised: done when the remote has the head, else the failure."""
        push(Git(push_raises=True))
        with self.assertRaises(outcomes.Failure):
            push(Git(push_raises=True, remote="c" * 40))

    def test_a_remote_that_cannot_be_read_shows_nothing(self) -> None:
        """A failed read is not a sha."""

        same(
            hub.Git(_run=lambda args: fail(128, "no remote")).remote_is("b", ""), False
        )
