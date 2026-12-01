"""A push is its own result and the remote is not read after it (pitboss#579)."""

import unittest

from pitboss import actions, hub, outcomes
from pitboss.kinds import Action as Verb

from .doubles import HEAD, Git, Recording
from .patterns import same

PR_BRANCH = "branch"


def push(git: Recording) -> None:
    """Push the PR's head through the edge.

    Args:
        git: the double.
    """
    write = actions.Write(do=Verb.PUSH, number=3, branch=PR_BRANCH, head=HEAD)
    hub.Git(_run=git).write(write)


class TestPush(unittest.TestCase):
    """The push is the last call."""

    def test_the_push_is_the_last_call(self) -> None:
        """No read of the remote follows it."""
        git = Git()
        push(git)
        same(git.calls[-1], ["push", "origin", f"HEAD:{PR_BRANCH}"])

    def test_a_push_that_failed_is_a_failure(self) -> None:
        """The command's own failure is raised."""
        with self.assertRaises(outcomes.Failure):
            push(Git(push_raises=True))
