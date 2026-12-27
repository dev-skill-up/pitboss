"""Taking a PR out of draft arms its auto-merge, in the same action (#667).

A draft cannot be armed: the probe dev-skill-up/pitboss#669 (a draft, closed at once)
got ``PUT pulls/669/ccr/auto_merge`` -> HTTP 422 "Pull request is a draft". A green
PR cannot be armed either: pitboss#666 got "Pull request is in clean status" and was
merged by hand. So the one moment a PR pitboss opened can be armed is when UNDRAFT
marks it ready.

GitHub counts a draft's skipped checks as passed, so it may refuse the arming then:
bats-lang/bats#811 got "Pull request is in clean status" (pitboss#748). The ready write
was made, so UNDRAFT is done; the next parse says the PR is unarmed once its checks run
(``test_unarmed.py``).
"""

import unittest

from hamcrest import assert_that, equal_to

from pitboss import actions, dispatch, hub, outcomes
from pitboss import any_state
from pitboss import states as s
from pitboss.kinds import Action as Verb

from . import doubles as dbl
from . import patterns as pat

READY = ["api", "-X", "POST", "repos/o/r/pulls/3/ccr/ready_for_review"]
ARM = ["api", "-X", "PUT", "repos/o/r/pulls/3/ccr/auto_merge", "-f"]
REFUSED = "gh: Pull request Pull request is in {} status (HTTP 422)"
OUT, WROTE = pat.ran(Verb.UNDRAFT, s.DraftApproved(pr=dbl.PR))


class TestUndraftArms(unittest.TestCase):
    """UNDRAFT marks the PR ready, then enables its auto-merge."""

    def test_the_writes(self) -> None:
        """Ready for review, then auto-merge, and the action is UNDRAFT."""
        assert_that(
            (OUT, WROTE),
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
        calls = [list(c[: len(ARM)]) for w in WROTE for c in pat.calls_of(w)]
        assert_that(calls, equal_to([READY, ARM]))


def refused(do: Verb, state: any_state.State, said: str) -> outcomes.Outcome:
    """Run an action against a GitHub that refuses to arm the PR and nothing else.

    Args:
        do: the action.
        state: the state it is run on.
        said: the refusal.

    Returns:
        The outcome.
    """
    failure = outcomes.Failure.of(status=1, message=said)
    call = " ".join([*ARM, "merge_method=merge"])
    edge = hub.Github(_repo="o/r", _run=dbl.Scripted(answers={call: failure}))
    return dispatch.run(do, state, actions.Ask(), edge)


class TestRefusedArming(unittest.TestCase):
    """A PR GitHub could merge now is ready and not armed: UNDRAFT is done."""

    def test_mergeable_now_is_done(self) -> None:
        """bats#811, and the words for a PR whose check that is not required runs."""
        state = s.DraftApproved(pr=dbl.PR)
        said = [REFUSED.format(x) for x in ("clean", "unstable")]
        found = [refused(Verb.UNDRAFT, state, x) for x in said]
        assert_that(found, equal_to([actions.Done(do=Verb.UNDRAFT)] * 2))

    def test_another_refusal_is_failed(self) -> None:
        """What GitHub refuses for another reason is said as it said it."""
        said = "gh: Auto merge is not allowed for this repository (HTTP 422)"
        found = refused(Verb.UNDRAFT, s.DraftApproved(pr=dbl.PR), said)
        failed = outcomes.Failed(do=Verb.UNDRAFT, status=1, message=said)
        assert_that(found, equal_to(failed))

    def test_an_enqueue_refused_so_is_failed(self) -> None:
        """ENQUEUE's one write is the arming, so its refusal is no Done."""
        said = REFUSED.format("clean")
        found = refused(Verb.ENQUEUE, s.Queueable(pr=dbl.PR, repo="o/r"), said)
        failed = outcomes.Failed(do=Verb.ENQUEUE, status=1, message=said)
        assert_that(found, equal_to(failed))
