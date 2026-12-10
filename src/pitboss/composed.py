"""The comments the actions write, in the forms the parser reads."""

from collections.abc import Callable, Mapping, Sequence

from . import asks
from . import states as s
from . import handles
from . import kinds
from . import ticket_states
from . import ticketed

GATE_FIRST = "## Adversarial review"
Reviewable = s.Subjected | s.Pinned | s.Refused
# The caller says each before its action runs (keyword: act-flags, pitboss#636).
GRADE_TEXT: Mapping[kinds.Grade | None, str] = {
    kinds.Grade.APPROVED: "approved",
    kinds.Grade.CHANGES_NEEDED: "changes needed",
}
VERDICT_TEXT: Mapping[kinds.Verdict | None, str] = {
    kinds.Verdict.OK: "ok",
    kinds.Verdict.REFUSED: "refused",
}
RULING_TEXT: Mapping[kinds.Ruling | None, str] = {
    kinds.Ruling.STEPS: "do these steps",
    kinds.Ruling.ESCALATE: "escalate to the owner",
}


def ticket_lines(subject: s.Subject) -> Sequence[str]:
    """Say each ticket the PR fixes with the digest of its body.

    Args:
        subject: what a review records.

    Returns:
        One line for each ticket, in the order of its address.
    """
    ordered = sorted(subject.tickets, key=lambda t: (t[0].repo, t[0].number))
    return [f"Ticket: {r.repo}#{r.number} {digest}" for r, digest in ordered]


def one_line(said: str) -> str:
    """Put a statement on one line.

    Args:
        said: what the reviewer wrote.

    Returns:
        The words, separated by single spaces.
    """
    return " ".join(said.split())


def check_lines(ask: asks.Ask) -> Sequence[str]:
    """Say each statement the quire lint asks of a review, each on a line of its own.

    Args:
        ask: what the reviewer says of each.

    Returns:
        The three lines.
    """
    return [
        f"Overlap check: {one_line(ask.overlap_check)}",
        f"Quarantine check: {one_line(ask.quarantine_check)}",
        f"Race check: {one_line(ask.race_check)}",
    ]


def overall_of(ask: asks.Ask) -> str:
    """Say the grade a review gives overall: approved only when every grade is.

    Args:
        ask: the grades.

    Returns:
        The words of the lowest grade.
    """
    return GRADE_TEXT[asks.lowest(ask)]


def review_text(ask: asks.Ask, state: Reviewable) -> str:
    """Compose a review comment in the form the queue reads.

    Args:
        ask: the grades and the grounds.
        state: the PR and what the review records.

    Returns:
        The comment.
    """
    overall = overall_of(ask)
    mine = state.subject
    lines = [
        f"Independent review (a separate reviewer agent, not the author) of head "
        f"{state.pr.head}: {overall}",
        f"Plan: {GRADE_TEXT[ask.plan]}",
        *[f"Execution: {GRADE_TEXT[g]}" for g in ask.execution],
        *[f"Verdict: {overall}" for _ in ask.execution],
        f"Body: {mine.body_digest}",
        f"Plan-digest: {mine.plan_digest}",
        *ticket_lines(mine),
        *check_lines(ask),
        "",
        ask.text,
    ]
    return "\n".join(lines)


def ascii_only(said: str) -> str:
    """Write what a gate reads: ASCII, no fence, no tag, no link definition.

    The gate refuses a review with a character outside ASCII, a code fence, an
    HTML tag or comment, a link definition, or a second ``Verdict:`` or
    ``Reviewed:`` line, so the grounds are written without them.

    Args:
        said: the grounds.

    Returns:
        The grounds, as the gate reads them.
    """
    kept = said.encode("ascii", "replace").decode("ascii")
    plain = "".join(c for c in kept if c in "\n\t" or " " <= c <= "~")
    swaps = {"`": "'", "~": "-", "<": "&lt;", "[": "(", "]": ")"}
    swapped = "".join(swaps.get(c, c) for c in plain)
    return swapped.replace("Verdict:", "Verdict -").replace("Reviewed:", "Reviewed -")


def gate_text(ask: asks.Ask, state: Reviewable | s.Plain) -> str:
    """Compose a review comment in the form of a gate.

    Args:
        ask: the grades and the grounds.
        state: the PR.

    Returns:
        The comment: its first line, the head it reviewed, the grounds and the one
        verdict, which approves only when every grade does.
    """
    overall = overall_of(ask)
    return "\n".join(
        [
            GATE_FIRST,
            "",
            "Reviewer: a separate reviewer agent",
            f"Reviewed: {state.pr.head}",
            "",
            ascii_only(ask.text),
            "",
            f"Verdict: {overall}",
        ]
    )


WRITERS: Mapping[kinds.Form, Callable[[asks.Ask, Reviewable], str]] = {
    kinds.Form.INDEPENDENT: review_text,
    kinds.Form.ADVERSARIAL: gate_text,
}


def each_form(ask: asks.Ask, state: Reviewable) -> Sequence[str]:
    """Compose a review in each form the state says.

    Args:
        ask: the grades and the grounds.
        state: the PR and what the review records.

    Returns:
        One comment for each form, in the order of the state's forms.
    """
    return [WRITERS[f](ask, state) for f in state.subject.forms]


def plan_check_text(ask: asks.Ask, state: s.Subjected | s.PlanRefused) -> str:
    """Compose a plan check comment in the form the queue reads.

    Args:
        ask: what the check says.
        state: the PR and the Plan the check is of.

    Returns:
        The comment, which records the digest of the Plan it checked.
    """
    lines = [
        "Plan check",
        f"Plan check: {VERDICT_TEXT[ask.verdict]}",
        f"Plan-digest: {state.subject.plan_digest}",
        "",
        ask.text,
    ]
    return "\n".join(lines).rstrip()


def ruling_text(ask: asks.Ask, state: s.RejectedAgain) -> str:
    """Compose a ruling comment in the form the queue reads.

    Args:
        ask: the ruling.
        state: the PR and what the ruling records.

    Returns:
        The comment.
    """
    return "\n".join(
        [
            f"Opus ruling at head {state.pr.head}.",
            f"Ruling: {RULING_TEXT[ask.ruling]}",
            f"Body: {state.subject.body_digest}",
            "",
            ask.text,
        ]
    )


def steps_done_text(state: s.RulingSteps) -> str:
    """Compose the comment the parser reads as the end of the newest ruling.

    Args:
        state: the PR and the ruling's steps.

    Returns:
        The comment.
    """
    return "\n".join(
        [
            f"Ruling steps done at head {state.pr.head}.",
            f"Body: {state.body}",
            "",
            state.steps,
        ]
    )


def rerun_texts(state: s.Outdated) -> Sequence[str]:
    """Compose the comment that runs the checks that listen for comments again.

    Args:
        state: the PR and its stale statuses.

    Returns:
        The comment, none when no status listens for one.
    """
    text = f"Run {', '.join(state.checks)} again at head {state.pr.head}."
    return [text] if state.checks else []


def blocked_text(on: Sequence[handles.Ref]) -> str:
    """Compose the line the parser reads as a dependency.

    Args:
        on: the items the PR cannot be worked on until.

    Returns:
        The comment.
    """
    return f"This cannot be worked on until {handles.waits_of(on)}."


def blocked_body(body: str, on: Sequence[handles.Ref]) -> str:
    """Add the line the parser reads as a dependency to a ticket's body.

    Args:
        body: the body.
        on: the items the ticket cannot be worked on until.

    Returns:
        The body with the line before its Done-when, so the line is no claim.
    """
    lines = body.rstrip("\n").split("\n")
    marks = [i for i, line in enumerate(lines) if line == "## Done when"]
    at = marks[-1] if marks else len(lines)
    head, tail = "\n".join(lines[:at]).rstrip(), "\n".join(lines[at:])
    return "\n\n".join(x for x in (head, blocked_text(on), tail) if x) + "\n"


def ticket_body(form: ticketed.TicketForm) -> str:
    """Write a ticket's body in the form the parser reads back.

    Args:
        form: the ticket.

    Returns:
        Its text, then the Done-when heading and one bullet for each claim.
    """
    bullets = [f"- {c.claim} (evidence: `{c.evidence}`)" for c in form.done_when]
    parts = [form.body.strip(), "## Done when", "\n".join(bullets)]
    return "\n\n".join(x for x in parts if x) + "\n"


def impossible_text(brief: str, ruling: str) -> str:
    """Compose the comment that says only the owner can act, and why.

    Args:
        brief: what the state is.
        ruling: the link to the owner's ruling that says so.

    Returns:
        The comment.
    """
    return f"Only the owner can act on this: {brief}\n\nRuling: {ruling}\n"


def stalled_text(brief: str, on: str, waited: str, until: str) -> str:
    """Compose the comment that says a wait outlived its bound.

    Args:
        brief: what the state was.
        on: the event it waits on.
        waited: how long the item has not changed.
        until: how long it may wait.

    Returns:
        The comment.
    """
    return f"This waited on {on} for {waited}, more than the {until} it may: {brief}\n"


def bug_body(described: str) -> str:
    """Compose the ticket for an input the parser could not read.

    Args:
        described: the source, the field and what it held.

    Returns:
        The body.
    """
    return f"pitboss could not read an input and named no state for it: {described}\n"


def stage_form(
    state: ticket_states.TicketSplit, step: ticket_states.Stage
) -> ticketed.TicketForm:
    """Make the ticket of one step a parent lists, in the parent's own words.

    Args:
        state: the step the ticket is, and the parent that lists its steps.
        step: the step to make it for.

    Returns:
        The ticket's own form for the step it is when it is not filed yet, else a
        form in the words of the parent, in the priority the parent has.
    """
    parent = f"{state.parent.repo}#{state.parent.number}"
    words = f"Stage {step.number} of the plan on {parent}"
    if step.number == state.stage and state.number == 0:
        return state.form
    return ticketed.TicketForm(
        title=words,
        priority=state.priority,
        body=f"{words}: {step.text}",
        done_when=[],
    )


def stage_tickets(state: ticket_states.TicketSplit) -> Sequence[ticketed.TicketForm]:
    """Make the ticket of each step a parent lists, but one already filed.

    Args:
        state: the step and the parent that lists its steps.

    Returns:
        A form for each listed step, none for the step the ticket is when it is
        filed already.
    """
    return [
        stage_form(state, x)
        for x in state.steps
        if not (x.number == state.stage and state.number)
    ]


def broken_into(state: ticket_states.TicketSplit) -> str:
    """Compose the comment that closes a parent along its steps.

    Args:
        state: the step and the parent that lists its steps.

    Returns:
        ``Broken into`` and a line for each step.
    """
    lines = [f"- stage {x.number}: {x.text}" for x in state.steps]
    return (
        "Broken into a ticket for each stage of its plan:\n" + "\n".join(lines) + "\n"
    )
