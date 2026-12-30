"""Pieces and steps: a text that says it is one of another ticket (pitboss#569, #611).

One task is one thing fixed, and a migration across many callers is one task. A text
that says it is a piece, a step or a part of another item, or stage N of it, is read
as the state of a piece of that item, and only the parser reads it.

A parent that lists its steps (a heading that says stages or steps, and under it a
table or a numbered list, one row for each; else a sentence that lists the files its
Done-when names, ``file_steps``) is broken along them: a ticket that says it is stage N
of an open parent that lists a stage N, or that names one listed file, is
``TicketSplit``. Any other piece of an open parent is ``TicketPiece``, and is refused.
"""

import re
from collections.abc import Sequence

from . import blocking, file_steps, handles, priorities
from .fields import text_or_empty
from .kinds import Source
from .bad import Bad
from .reading import joined, one
from .ticket_states import Stage, TicketNeedsPr, TicketPiece, TicketSplit
from .ticketed import TicketForm

PIECE = blocking.after(r"(?:piece|step|part|stage)(?:\s+(?P<stage>\d+))? of")
HEADING = re.compile(r"(?im)^#{1,6}\s.*\b(?:stage|stages|staged|step|steps)\b")
ANY_HEADING = re.compile(r"^#{1,6}\s", re.M)
ROW = re.compile(
    r"(?im)^\s*(?:\|\s*(?:stage\s*)?\**(?P<cell>\d+)\**\s*\|\s*(?P<table>[^|\n]*)"
    r"|(?P<item>\d+)[.)]\s+(?P<list>[^\n]*))"
)


def refs_of(
    pattern: re.Pattern[str], text: str, repo: str
) -> Sequence[tuple[re.Match[str], handles.Ref]]:
    """Read each item a clause names, with the match that opens the clause.

    Args:
        pattern: what opens a clause.
        text: a body.
        repo: ``owner/name`` for a bare ``#N``.

    Returns:
        Each match with each item its clause names.
    """
    named = blocking.named_in(text, repo)
    return [
        (each, r)
        for each in pattern.finditer(text)
        for r in blocking.refs_in(blocking.clause_of(text, each), repo, named)
    ]


def parents(text: str, repo: str) -> Sequence[handles.Ref]:
    """Read the items a text says it is a piece of.

    Args:
        text: a body.
        repo: ``owner/name`` for a bare ``#N``.

    Returns:
        Each item once, in the order of its address.
    """
    return blocking.ordered(r for _, r in refs_of(PIECE, text, repo))


def stages_of(text: str, repo: str) -> Sequence[tuple[int, handles.Ref]]:
    """Read the steps a text says it is, and of which item.

    Args:
        text: a body.
        repo: ``owner/name`` for a bare ``#N``.

    Returns:
        Each step number with each item it is a step of.
    """
    return [
        (int(each["stage"]), r)
        for each, r in refs_of(PIECE, text, repo)
        if each["stage"]
    ]


def staged(text: str, repo: str) -> Sequence[handles.Ref]:
    """Read the items of this repository a text says it is a numbered step of.

    Args:
        text: a body.
        repo: ``owner/name``.

    Returns:
        Each item once, in the order of its address; an item of another repository
        is not broken along its steps from here.
    """
    return blocking.ordered(
        r for _, r in stages_of(text, repo) if r.repo == handles.folded(repo)
    )


def listed(text: str) -> Sequence[Stage]:
    """Read the steps a text lists.

    Args:
        text: the body of an item and its comments.

    Returns:
        The rows of the table or the numbered list under the first heading that says
        stages or steps, up to the next heading; none when it has no such heading.
    """
    starts = [m.end() for m in HEADING.finditer(text)]
    section = text[slice(starts[0], None)] if starts else ""
    after = ANY_HEADING.search(section)
    rows = ROW.finditer(section[: after.start()] if after else section)
    return [
        Stage(
            number=int(r["cell"] or r["item"]),
            text=(r["table"] or r["list"]).strip(),
        )
        for r in rows
    ]


def comments_text(answer: str) -> str:
    """Join the comments of an item into one text.

    Args:
        answer: the answer of its comments.

    Returns:
        Their bodies, one after the other; none when the answer cannot be read.
    """
    try:
        return "\n\n".join(
            text_or_empty(Source.COMMENTS, x, "body")
            for x in joined(Source.COMMENTS, answer)
        )
    except Bad:
        return ""


def own_text(answer: str, plan: str) -> str:
    """Join an item's body and its comments into the text that lists its steps.

    Args:
        answer: the issue answer of the item.
        plan: the text of its comments.

    Returns:
        The body, then the comments.
    """
    body = text_or_empty(Source.ISSUE, one(Source.ISSUE, answer), "body")
    return f"{body}\n\n{plan}"


def plan_of(
    form: TicketForm, wanted: int, answer: str, plan: str
) -> tuple[int | None, Sequence[Stage]]:
    """Read the steps an item lists, and which of them a ticket is.

    Args:
        form: what the ticket says of itself.
        wanted: the number of the step it says it is.
        answer: the issue answer of the item.
        plan: the text of its comments.

    Returns:
        The number of the step, none when no step is the ticket, and every step.
    """
    numbered = listed(own_text(answer, plan))
    if numbered:
        return wanted, numbered
    files = file_steps.listed(own_text(answer, ""))
    return file_steps.step_named(form, files), list(files.values())


def step_of(
    number: int, form: TicketForm, known: handles.Known, step: tuple[int, handles.Ref]
) -> TicketSplit | None:
    """Read whether an open item lists the step a ticket says it is.

    Args:
        number: the ticket, 0 when it is not filed yet.
        form: what it says of itself.
        known: what was read of the items it names.
        step: the step it says it is, and the item it says it is a step of.

    Returns:
        ``TicketSplit`` when the item lists that step, else none.
    """
    wanted, item = step
    answer = known.answers[item]
    stage, plan = plan_of(form, wanted, answer, known.plans.get(item, ""))
    if stage is None or not {wanted, stage} <= {x.number for x in plan}:
        return None
    return TicketSplit(
        number=number,
        form=form,
        parent=item,
        stage=stage,
        steps=plan,
        priority=priorities.priority_of(one(Source.ISSUE, answer)) or form.priority,
    )


def split_of(
    number: int, form: TicketForm, repo: str, known: handles.Known
) -> TicketSplit | TicketPiece | None:
    """Read whether a ticket is a step or a piece of an item that is open.

    Args:
        number: the ticket, 0 when it is not filed yet.
        form: what it says of itself.
        repo: ``owner/name`` for a bare ``#N``.
        known: what was read of the items it names.

    Returns:
        ``TicketSplit`` when an open item lists the step it says it is,
        ``TicketPiece`` for any other open item it says it is a piece of, none when
        no item is open.
    """
    open_ones = blocking.open_among(known.answers, parents(form.body, repo))
    steps = [
        (n, r)
        for n, r in stages_of(form.body, repo)
        if r in open_ones and r.repo == handles.folded(repo)
    ]
    found = [x for x in (step_of(number, form, known, st) for st in steps) if x]
    piece = TicketPiece(number=number, parents=open_ones) if open_ones else None
    return next(iter(found), piece)


def new_ticket(
    form: TicketForm, repo: str, known: handles.Known
) -> TicketNeedsPr | TicketSplit | TicketPiece:
    """Read a ticket that is not filed yet: its form, and what it is a piece of.

    Args:
        form: what it says of itself.
        repo: ``owner/name`` for a bare ``#N``.
        known: what was read of the items it names.

    Returns:
        ``TicketSplit`` or ``TicketPiece`` (number 0) when one of them is open, else
        ``TicketNeedsPr``.
    """
    return split_of(0, form, repo, known) or TicketNeedsPr(number=0, form=form)
