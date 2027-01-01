"""An approval of a PR that adds a .md or .rst line is refused (keyword: markup-lines).

``dispatch`` runs the actions that approve a PR (a plan check that passes the Plan,
a review that approves) through ``unmarked`` (pitboss#343, #635): the action is
refused, nothing written, while the diff adds a line to a ``.md`` or ``.rst`` file,
and the refusal names each file and its count. The rule is ``markup.held``, which
``facets.review_of`` also asks of an approval already posted, so check-ready and
the merge that follows never pass one.
"""

from collections.abc import Callable, Mapping
from typing import Protocol, TypeVar

from . import kinds, markup, outcomes
from .asks import Ask, Verdict, lowest
from .kinds import Action as Verb
from .states import Subject
from .writes import Hub


def approves(ask: Ask) -> bool:
    """Say whether a review approves: every grade it gives does.

    Args:
        ask: the grades.

    Returns:
        Whether it approves.
    """
    return lowest(ask) is kinds.Grade.APPROVED


def passes(ask: Ask) -> bool:
    """Say whether a plan check passes the Plan.

    Args:
        ask: what the check says.

    Returns:
        Whether it does.
    """
    return ask.verdict is Verdict.OK


APPROVES: Mapping[Verb, Callable[[Ask], bool]] = {
    Verb.PLAN_CHECK: passes,
    Verb.REVIEW: approves,
    Verb.REVIEW_PLAN: approves,
}


class Recorded(Protocol):
    """A state that carries what a review records of the PR."""

    @property
    def subject(self) -> Subject:
        """What a review records.

        Returns:
            The subject.
        """


Kind = TypeVar("Kind", bound=Recorded)
Act = Callable[[Kind, Ask, Hub], outcomes.Outcome]


def unmarked(do: Verb, act: Act[Kind]) -> Act[Kind]:
    """Make an action that refuses to approve a PR adding a .md or .rst line.

    Args:
        do: the action, whose ``APPROVES`` says when the caller approves.
        act: the action.

    Returns:
        The action, refused with the files named when the caller approves and the
        diff adds a line to one.
    """

    def guarded(state: Kind, ask: Ask, hub: Hub) -> outcomes.Outcome:
        """Run ``act`` unless it approves a diff that adds a .md or .rst line.

        Args:
            state: the PR.
            ask: what the caller gives.
            hub: the edge that writes.

        Returns:
            What ``act`` did, or ``Refused``.
        """
        added = state.subject.markup
        if markup.held(added, APPROVES[do](ask)):
            return outcomes.Refused(do=do, why=markup.said(added))
        return act(state, ask, hub)

    return guarded
