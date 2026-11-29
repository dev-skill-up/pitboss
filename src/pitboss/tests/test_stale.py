"""A red status older than the newest check is Outdated; a comment reruns it."""

import dataclasses
import json
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, contains_string, equal_to, instance_of

from pitboss import actions, hub, machine
from pitboss import states as s
from pitboss.states import Action as Verb

from . import world
from .doubles import ran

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


def read(name: str, at: str, done: str | None = NEW) -> s.PullState | s.Unparseable:
    """Parse a PR whose one status is red.

    Args:
        name: the status's context.
        at: when the status was last updated.
        done: when the newest check finished.

    Returns:
        The state.
    """
    return world.state(checks=checks_done(done), statuses=status(name, at))


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Record:
    """A ``gh`` that remembers what it was asked.

    Attributes:
        calls: the calls.
    """

    calls: list[Sequence[str]] = dataclasses.field(  # noqa: SLD801, SLD803
        default_factory=list
    )

    def __call__(self, args: Sequence[str]) -> str:
        """Remember one call.

        Args:
            args: the arguments of ``gh``.

        Returns:
            Nothing.
        """
        self.calls.append(args)
        return ""


def written(do: Verb) -> Sequence[str]:
    """Write a comment of an action to PR 3 and say what ``gh`` was asked.

    Args:
        do: the action.

    Returns:
        The call.
    """
    record = Record()
    hub.Github(_repo="o/r", _run=record).write(actions.Write(do=do, number=3, text="x"))
    return record.calls[0]


class TestOutdated(unittest.TestCase):
    """Outdated."""

    def test_old_red_status_that_listens_for_comments_is_outdated(self) -> None:
        """The status predates the newest check: a comment reruns it."""
        found = read("guidelines-lint", OLD)
        assert isinstance(found, s.Outdated)
        assert_that(found.checks, equal_to(["guidelines-lint"]))
        assert_that(machine.next_rule(found).do, equal_to(Verb.RERUN))  # noqa: SLD801

    def test_a_status_newer_than_the_checks_is_red(self) -> None:
        """After the rerun it is red for good: a push fixes it."""
        found = read("guidelines-lint", "2026-11-29T17:30:00Z")
        assert_that(found, instance_of(s.CheckRed))  # noqa: SLD801
        assert_that(machine.next_rule(found).do, equal_to(Verb.PUSH))  # noqa: SLD801

    def test_a_status_no_comment_reruns_is_red(self) -> None:
        """A status that does not listen for comments is never Outdated."""
        assert_that(read("text-lint", OLD), instance_of(s.CheckRed))

    def test_no_finished_check_leaves_it_red(self) -> None:
        """Nothing to be older than."""
        assert_that(read("guidelines-lint", OLD, None), instance_of(s.CheckRed))

    def test_a_time_that_is_none_is_unparseable(self) -> None:
        """A time GitHub does not write is not read."""
        found = read("guidelines-lint", "yesterday")
        assert_that(  # noqa: SLD801
            world.why(found), equal_to((s.Source.STATUSES, "updated_at"))
        )  # noqa: SLD801

    def test_a_time_without_a_zone_is_unparseable(self) -> None:
        """A time with no zone is not a moment."""
        found = read("guidelines-lint", "2026-11-25T15:58:22")
        assert_that(found, instance_of(s.Unparseable))  # noqa: SLD801

    def test_a_real_failure_wins(self) -> None:
        """A failed check is fixed by a push, stale status or not."""
        found = world.state(
            run=(("ci", "completed", "failure"),),
            statuses=status("guidelines-lint", OLD),
        )
        assert_that(found, instance_of(s.CheckRed))  # noqa: SLD801

    def test_the_rerun_is_a_comment_naming_the_head(self) -> None:
        """The comment is plain text."""
        found = read("guidelines-lint", OLD)
        assert isinstance(found, s.Outdated)
        out, wrote = ran(Verb.RERUN, found)  # noqa: SLD801
        assert_that(out, equal_to(actions.Done(do=Verb.RERUN)))
        assert_that(wrote[0].text, contains_string("guidelines-lint"))
        assert_that(wrote[0].text, contains_string(found.pr.head))

    def test_the_rerun_posts_to_the_pr(self) -> None:
        """A comment on the PR is what the check listens for."""
        call = written(Verb.RERUN)
        assert_that(call[3], equal_to("repos/o/r/issues/3/comments"))
        assert_that(call[-1], equal_to("body=x"))

    def test_each_comment_route_is_the_same_call(self) -> None:
        """Plan review, rerun and block post a comment."""
        calls: Sequence[Sequence[str]] = [
            written(do) for do in (Verb.REVIEW_PLAN, Verb.BLOCK, Verb.RERUN)
        ]
        assert_that(len({tuple(c) for c in calls}), equal_to(1))
        assert_that(hub.ROUTES[Verb.BLOCK][1], equal_to("issues/{n}/comments"))
