"""A ticket open again after a PR that fixes it merged is the owner's (pitboss#634).

The data is bats-lang/bats#716 reopened after its fix merged
(``real.REOPENED_TICKET``).
"""

import unittest

from pitboss import handles, kinds, machine, reopening, tickets
import pitboss.ticket_states as ticket_states
from pitboss.kinds import Tag

from .cliworld import issues
from .patterns import briefed, same, why_is
from .real import REOPENED_ISSUE as ISSUE, REOPENED_ROW as ROW
from .real import REOPENED_TIMELINE as TIMELINE, Row

REPO = "bats-lang/bats"
TICKET = handles.Ref(repo=REPO, number=716)
FIX = handles.Ref(repo=REPO, number=717)
REOPENED = ticket_states.TicketReopened(number=716, pulls=[FIX])


def read_with(timeline: str) -> object:
    """Read bats#716 with a timeline answer.

    Args:
        timeline: the answer.

    Returns:
        Its state.
    """
    return tickets.issue(ISSUE, TICKET, [], handles.Known(timelines={TICKET: timeline}))


def event(**over: object) -> Row:
    """Make a cross-reference of a merged PR of bats that fixes bats#716.

    Args:
        **over: the fields of the PR to replace.

    Returns:
        The event.
    """
    pull = {"merged_at": "2026-12-06T06:50:09Z"}
    issue = {
        "number": 800,
        "body": "Fixes #716",
        "pull_request": pull,
        "repository": {"full_name": REPO},
    }
    return {"event": "cross-referenced", "source": {"issue": {**issue, **over}}}


def merged_in(*events: Row) -> object:
    """Read bats#716 with a timeline of the events.

    Args:
        *events: the events.

    Returns:
        Its state.
    """
    return read_with(issues(*events))


def needs_pr(found: object) -> None:
    """Say a state is a ticket to open a PR for.

    Args:
        found: the state.
    """
    same(isinstance(found, ticket_states.TicketNeedsPr), True)


class TestParse(unittest.TestCase):
    """The parse of a reopened ticket reads the merged PRs that fix it."""

    def test_bats_716_is_reopened_after_717(self) -> None:
        """bats#716 is not a ticket to open a PR for: #717 fixed it and merged."""
        same(read_with(TIMELINE), REOPENED)

    def test_its_rule_is_the_owners(self) -> None:
        """A ticket is never reopened: the owner's ruling, no action and no wait."""
        same(machine.ruling_of(REOPENED), f"{machine.RULES_OF_THE_SWEEP}#L190-L195")
        same(machine.next_rule(REOPENED).then, (Tag.TICKET_REOPENED,))

    def test_its_brief_names_the_merged_pr(self) -> None:
        """The brief says the PR that merged and who acts."""
        briefed(REOPENED, "ticket #716: reopened after bats-lang/bats#717 merged;")

    def test_a_ticket_never_reopened_needs_a_pr(self) -> None:
        """A ticket that was never closed is not read for merged PRs."""
        found = tickets.issue(issues({**ROW, "state_reason": None}), TICKET, [])
        needs_pr(found)

    def test_an_open_pr_still_fixes_a_reopened_ticket(self) -> None:
        """A reopened ticket with an open PR that fixes it waits for that PR."""
        found = tickets.ticket(ROW, REPO, {TICKET: 900}, handles.Known())
        same(found, ticket_states.TicketHasPr(number=716, pull=900))

    def test_no_merged_pr_fixes_it(self) -> None:
        """A reopened ticket that no merged PR fixes needs a PR."""
        found = merged_in(event(body="Fixes #715"), event(body="`Fixes #716`"))
        needs_pr(found)

    def test_a_pr_not_merged(self) -> None:
        """A PR closed without a merge fixes nothing."""
        found = merged_in(event(pull_request={"merged_at": None}))
        needs_pr(found)

    def test_an_issue_that_names_it(self) -> None:
        """An issue that says ``Fixes #716`` is no PR."""
        issue = {"number": 1, "body": "Fixes #716", "repository": {"full_name": REPO}}
        found = merged_in({"event": "cross-referenced", "source": {"issue": issue}})
        needs_pr(found)

    def test_a_pr_of_another_repository(self) -> None:
        """A PR of another repository fixes it by its full address."""
        other = {"full_name": "bats-lang/quire"}
        fixes = event(number=7, repository=other, body="Fixes bats-lang/bats#716")
        bare = event(number=8, repository=other)
        found = merged_in(fixes, bare, fixes)
        quire = handles.Ref(repo="bats-lang/quire", number=7)
        same(found, ticket_states.TicketReopened(number=716, pulls=[quire]))

    def test_a_timeline_not_read(self) -> None:
        """A reopened ticket whose timeline was not read is unparseable."""
        why_is(tickets.issue(ISSUE, TICKET, []), kinds.Source.ISSUE, "timeline")

    def test_a_timeline_that_is_no_answer(self) -> None:
        """A timeline that is not JSON is unparseable."""
        why_is(read_with("gh: Not Found (HTTP 404)"), kinds.Source.ISSUE, "json")

    def test_an_event_with_no_source(self) -> None:
        """A cross-reference with no source is unparseable."""
        found = merged_in({"event": "cross-referenced"})
        why_is(found, kinds.Source.ISSUE, "source")


class TestReopenedIn(unittest.TestCase):
    """The tickets whose timeline is read."""

    def test_only_reopened_tickets(self) -> None:
        """A ticket never closed and a reopened PR are not read."""
        never = {"number": 5, "state_reason": None}
        pull = {"number": 6, "state_reason": "reopened", "pull_request": {}}
        same(reopening.reopened_in(issues(ROW, never, pull), REPO), [TICKET])

    def test_an_answer_that_cannot_be_read(self) -> None:
        """An answer that is not JSON names none."""
        same(reopening.reopened_in("x", REPO), [])
