"""The rows of the parser's tables that name a state (``parse.py``).

Each takes the dossier of a PR and names the state of one row; ``parse.py`` holds
the tables that choose among them.
"""

import dataclasses
import enum
from collections.abc import Callable, Mapping

from . import facet_types as fc
from .seen import Dossier
from . import states as s
from . import handles, kinds
from .thread import grounds, ruling_words

Stage = Callable[[Dossier], s.PullState]


def words(c: Dossier) -> str:
    """Say the words of the newest comment, a ruling.

    Args:
        c: the case.

    Returns:
        Its ruling line and its grounds.
    """
    text = c.seen.texts[-1]
    return " ".join(x for x in (ruling_words(text), grounds(text)) if x)


def held_or(c: Dossier, waiting: str, hold: fc.Hold, ok: s.PullState) -> s.PullState:
    """Name a write as held when something holds it.

    Args:
        c: the case.
        waiting: the action that waits.
        hold: what holds it.
        ok: the state when nothing holds it.

    Returns:
        ``Held`` or the state as it is.
    """
    return {fc.Hold.NONE: ok}.get(
        hold, s.Held(pr=c.seen.pr, waiting=waiting, why=hold.value)
    )


def gated(c: Dossier) -> s.PullState:
    """Name the state of an approved PR the gate has not approved.

    Args:
        c: the case.

    Returns:
        ``Ungated``, reviewed in the gate's form.
    """
    gate = dataclasses.replace(c.seen.subject, forms=[kinds.Form.ADVERSARIAL])
    return s.Ungated(pr=c.seen.pr, subject=gate)


def merging(c: Dossier) -> s.PullState:
    """Name the state of an approved PR with green checks.

    Args:
        c: the case.

    Returns:
        The state it is ready in, held while a hold or runner pressure is on.
    """
    return held_or(c, "merge", c.facets.readiness.hold, c.seen.ready)


def undrafting(c: Dossier) -> s.PullState:
    """Name the state of an approved draft that wants no e2e run.

    Args:
        c: the case.

    Returns:
        ``DraftApproved``, held while a hold is on (pressure holds only dispatch).
    """
    kept = {fc.Hold.PRESSURE: fc.Hold.NONE}.get(
        c.facets.readiness.hold, c.facets.readiness.hold
    )
    return held_or(c, "undraft", kept, s.DraftApproved(pr=c.seen.pr))


def lacking(c: Dossier) -> s.PullState:
    """Name the state of a PR whose body lacks a section.

    Args:
        c: the case.

    Returns:
        ``NoSections`` with the sections it lacks.
    """
    names = [n for n in ("Plan", "Execution") if n not in c.seen.flags.sections.names]
    return s.NoSections(pr=c.seen.pr, missing=names)


def pr_of(c: Dossier) -> handles.Handle:
    """Say which PR a case is of.

    Args:
        c: the case.

    Returns:
        Its handle.
    """
    return c.seen.pr


def subject_of(c: Dossier) -> s.Subject:
    """Say what a review of a case records.

    Args:
        c: the case.

    Returns:
        The subject.
    """
    return c.seen.subject


def table[K: enum.Enum](
    rows: Mapping[K, Stage], facet: Callable[[fc.Facets], K]
) -> Stage:
    """Make a stage that reads one facet and runs the row for its value.

    Args:
        rows: the row for each value.
        facet: reads the facet.

    Returns:
        The stage.
    """
    return lambda c: rows[facet(c.facets)](c)
