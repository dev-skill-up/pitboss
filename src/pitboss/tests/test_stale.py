"""A red status older than the newest check is Outdated; a comment reruns it."""

import json
import unittest
from collections.abc import Sequence

from pitboss import actions, hub
from pitboss import states as s
from pitboss import kinds
from pitboss.kinds import Action as Verb, Tag

from . import patterns as pat

OLD = "2026-11-25T15:58:22Z"
NEW = "2026-11-29T17:11:20Z"


def checks_done(at: str | None) -> str:
    """One check run, finished at a time.

    Args:
        at: when it finished, none while it runs.

    Returns:
        The slurped answer.
    """
    run = {"id": 1, "name": "ci", "status": "completed", "conclusion": "success"}
    run |= {"check_suite": {"id": 1}}
    return json.dumps([{"check_runs": [{**run, "completed_at": at}]}])


def status(name: str, at: str, state: str = "failure") -> str:
    """One commit status.

    Args:
        name: its context.
        at: when it was last updated.
        state: what it says.

    Returns:
        The slurped answer.
    """
    row = {"id": 1, "context": name, "state": state, "updated_at": at}
    return json.dumps([{"statuses": [row]}])


def read(name: str, at: str, done: str | None = NEW) -> s.PullState | kinds.Unparseable:
    """Parse a PR whose one status is red.

    Args:
        name: the status's context.
        at: when the status was last updated.
        done: when the newest check finished.

    Returns:
        The state.
    """
    return pat.state(checks=checks_done(done), statuses=status(name, at))


def written(do: Verb) -> Sequence[str]:
    """Write a comment of an action to PR 3 and say what ``gh`` was asked.

    Args:
        do: the action.

    Returns:
        The call.
    """
    return pat.calls_of(actions.Write(do=do, number=3, text="x"))[0]


def outdated(name: str, at: str, done: str | None = NEW) -> s.Outdated:
    """Parse a PR whose one status is red and older than its checks.

    Args:
        name: the status's context.
        at: when the status was last updated.
        done: when the newest check finished.

    Returns:
        The state, which must be ``Outdated``.
    """
    found = read(name, at, done)
    assert isinstance(found, s.Outdated)
    return found


class TestOutdated(unittest.TestCase):
    """Outdated."""

    def test_old_red_status_that_listens_for_comments_is_outdated(self) -> None:
        """The status predates the newest check: a comment reruns it."""
        found = outdated("guidelines-lint", OLD)
        pat.moves(found, Tag.OUTDATED, Verb.RERUN)
        pat.same(found.checks, ["guidelines-lint"])

    def test_a_status_newer_than_the_checks_is_red(self) -> None:
        """After the rerun it is red for good: a push fixes it."""
        pat.moves(
            read("guidelines-lint", "2026-11-29T17:30:00Z"), Tag.CHECK_RED, Verb.PUSH
        )

    def test_a_status_no_comment_reruns_is_red(self) -> None:
        """A status that does not listen for comments is never Outdated."""
        pat.typed(read("text-lint", OLD), Tag.CHECK_RED)

    def test_no_finished_check_leaves_it_red(self) -> None:
        """Nothing to be older than."""
        pat.typed(read("guidelines-lint", OLD, None), Tag.CHECK_RED)

    def test_a_time_that_is_none_is_unparseable(self) -> None:
        """A time GitHub does not write is not read."""
        pat.why_is(
            read("guidelines-lint", "yesterday"), kinds.Source.STATUSES, "updated_at"
        )

    def test_a_time_without_a_zone_is_unparseable(self) -> None:
        """A time with no zone is not a moment."""
        pat.typed(read("guidelines-lint", "2026-11-25T15:58:22"), kinds.Unparseable)

    def test_a_real_failure_wins(self) -> None:
        """A failed check is fixed by a push, stale status or not."""
        pat.state_is(
            Tag.CHECK_RED,
            run=(("ci", "completed", "failure"),),
            statuses=status("guidelines-lint", OLD),
        )

    def test_the_rerun_is_a_comment_naming_the_head(self) -> None:
        """The comment is plain text."""
        found = outdated("guidelines-lint", OLD)
        out, wrote = pat.rerun_of(found)
        pat.same(out, actions.Done(do=Verb.RERUN))
        pat.has(wrote[0].text, "guidelines-lint")
        pat.has(wrote[0].text, found.pr.head)

    def test_the_rerun_posts_to_the_pr(self) -> None:
        """A comment on the PR is what the check listens for."""
        call = written(Verb.RERUN)
        pat.same(call[3], "repos/o/r/issues/3/comments")
        pat.same(call[-1], "body=x")

    def test_each_comment_route_is_the_same_call(self) -> None:
        """Plan review, rerun and block post a comment."""
        calls: Sequence[Sequence[str]] = [
            written(do) for do in (Verb.REVIEW_PLAN, Verb.BLOCK, Verb.RERUN)
        ]
        pat.same(len({tuple(c) for c in calls}), 1)
        pat.same(hub.ROUTES[Verb.BLOCK][1], "issues/{n}/comments")
