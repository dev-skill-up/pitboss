"""Taking a PR out of draft arms its auto-merge, in the same action (#667).

A draft cannot be armed: the probe dev-skill-up/pitboss#669 (a draft, closed at once)
got ``PUT pulls/669/ccr/auto_merge`` -> HTTP 422 "Pull request is a draft". A green
PR cannot be armed either: pitboss#666 got "Pull request is in clean status" and was
merged by hand. So the one moment a PR pitboss opened can be armed is when UNDRAFT
marks it ready.
"""

import unittest

from hamcrest import assert_that, equal_to

from pitboss import actions
from pitboss import states as s
from pitboss.kinds import Action as Verb

from . import doubles as dbl
from . import patterns as pat

READY = ["api", "-X", "POST", "repos/o/r/pulls/3/ccr/ready_for_review"]
ARM = ["api", "-X", "PUT", "repos/o/r/pulls/3/ccr/auto_merge", "-f"]


class TestUndraftArms(unittest.TestCase):
    """UNDRAFT marks the PR ready, then enables its auto-merge."""

    def test_the_writes(self) -> None:
        """Ready for review, then auto-merge, and the action is UNDRAFT."""
        out, wrote = pat.ran(Verb.UNDRAFT, s.DraftApproved(pr=dbl.PR))
        assert_that(
            (out, wrote),
            equal_to(
                (
                    actions.Done(do=Verb.UNDRAFT),
                    [
                        actions.Write(do=Verb.UNDRAFT, number=3),
                        actions.Write(do=Verb.ENQUEUE, number=3),
                    ],
                )
            ),
        )

    def test_the_calls(self) -> None:
        """What ``gh`` is asked, in order: the ready call, then the auto-merge call."""
        _, wrote = pat.ran(Verb.UNDRAFT, s.DraftApproved(pr=dbl.PR))
        calls = [list(c[: len(ARM)]) for w in wrote for c in pat.calls_of(w)]
        assert_that(calls, equal_to([READY, ARM]))
