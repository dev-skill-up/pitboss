"""What the parser reads of a PR before it names the state."""

import dataclasses
import datetime
from collections.abc import Sequence, Set

from . import facet_types as fc
from . import states as s
from . import handles, kinds
from .handles import Input, Note, Reds
from .bodies import Sectioned, sections_of
from .digests import plan_digests, text_digest
from .bad import Fields
from . import causes, ready_runs
from .fields import PULL_TEXT, moment, text_of, text_or_empty, truth, whole
from .reading import items, joined, one
from .blocking import still_open
from .lights import (
    Light,
    e2e_succeeded,
    forms_of,
    gates_of,
    lights_of,
    red_runs,
    refused_by,
)
from .pulls import author_of, branch_of, head_side, ready_of, refs, standing
from .thread import Event, ReviewNote, comment_form, thread
from .trust import Commented, vouched


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Texts:
    """What was read of one PR, as the text of each answer.

    Attributes:
        pull: the PR.
        commented: its comments, and the access of their authors (keyword: trust).
        checks: the check runs of its head.
        files: the files it changes.
        statuses: the commit statuses of its head.
        rules: the rules of its base branch.
        blockers: each item it waits for, with that item's answer.
        tickets: the text of each ticket its body fixes.
        learned: each branch a failed check's workflow checks out, as read.
        notes: what each failed check run says of its failed lines, as read.
    """

    pull: str
    commented: Commented
    checks: str
    files: str
    statuses: str = "[]"
    rules: str = "[]"
    blockers: Sequence[tuple[handles.Ref, str]] = ()
    tickets: Sequence[tuple[handles.Ref, str]] = ()
    learned: Sequence[Input] = ()
    notes: Sequence[Note] = ()


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Gates:
    """What the caller says of the world outside the PR.

    Attributes:
        hold: whether a hold is on.
        pressure: whether the runners are under pressure.
        sight: what of the PR the parser looks at (keyword: check-ready).
    """

    hold: bool = False
    pressure: bool = False
    sight: fc.Sight = fc.Sight.WHOLE


def holder(labels: Set[str], gates: Gates) -> str:
    """Say what holds the writes of a PR.

    Args:
        labels: its labels.
        gates: holds and pressure.

    Returns:
        ``hold label``, ``hold`` or empty.
    """
    held = {"hold label": "hold" in labels, "hold": gates.hold}
    return next((why for why, on in held.items() if on), "")


def ticket_digest(text: str) -> str:
    """Digest the body of a ticket.

    Args:
        text: the answer.

    Returns:
        The digest.
    """
    return text_digest(
        text_or_empty(kinds.Source.ISSUE, one(kinds.Source.ISSUE, text), "body")
    )


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Flags:
    """What a PR says about itself.

    Attributes:
        draft: whether it is a draft.
        conflict: whether it conflicts.
        held: what holds its writes, empty with nothing.
        pressed: whether the runner pressure withholds its writes but the undraft.
        e2e: whether it changes e2e files, has no e2e label and no e2e run of the
            head succeeded.
        sections: the sections the body has, and whether it is the relock's.
        digests: the Plan digests a review may record.
        behind: whether its rules require it to be up to date with a base it is
            behind.
        gate: what the gate statuses of the head say, empty with none.
        reds: why the failed checks failed, by what their workflows read.
    """

    draft: bool
    conflict: bool
    held: str
    pressed: bool
    e2e: bool
    sections: Sectioned
    digests: Sequence[str]
    behind: bool
    gate: str
    reds: Reds


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Seen:
    """What the parser reads of a PR before it names the state.

    Attributes:
        pr: its handle.
        subject: what a review records.
        events: the trusted comments that are forms, oldest first.
        texts: what each event says, as written, in the same order.
        reviews: its reviews, oldest first.
        lights: each check run, its name and what it says.
        flags: what it says about itself.
        refusal: what the lint said of the newest review comment, empty when it
            refused none.
        blocked: the open items it waits for.
        ready: the state it is in once approved and green: a plain merge, or a
            queue when its base branch requires one.
    """

    pr: handles.Handle
    subject: s.Subject
    events: Sequence[Event]
    texts: Sequence[str]
    reviews: Sequence[ReviewNote]
    lights: Sequence[tuple[str, Light]]
    flags: Flags
    refusal: str
    blocked: Sequence[handles.Ref]
    ready: s.Ready


def handle_of(pull: Fields, body: str, repo: str) -> handles.Handle:
    """Read the handle of a PR.

    Args:
        pull: the PR.
        body: its body.
        repo: ``owner/name``.

    Returns:
        Its handle.
    """
    head = head_side(pull)
    return handles.Handle(
        number=whole(kinds.Source.PULL, pull, "number"),
        head=PULL_TEXT(head, "sha"),
        branch=branch_of(pull),
        fixes=refs(body, repo),
    )


def labels_of(pull: Fields) -> Set[str]:
    """Read the labels of a PR.

    Args:
        pull: the PR.

    Returns:
        Their names.
    """
    return {
        PULL_TEXT(x, "name")
        for x in items(kinds.Source.PULL, "labels", pull.get("labels"))
    }


def files_of(text: str) -> Sequence[str]:
    """Read the files a PR changes.

    Args:
        text: the answer.

    Returns:
        Their names.
    """
    return [
        text_of(kinds.Source.FILES, f, "filename")
        for f in joined(kinds.Source.FILES, text)
    ]


def needs_e2e(files: Sequence[str], labels: Set[str], checks: str) -> bool:
    """Say whether a PR changes e2e files with no e2e label and no e2e run to show.

    Args:
        files: the files it changes.
        labels: its labels.
        checks: the check runs of its head.

    Returns:
        Whether an e2e run is wanted.
    """
    changes = any(f.startswith("e2e/") for f in files)
    return changes and "e2e" not in labels and not e2e_succeeded(checks)


def is_draft(pull: Fields) -> bool:
    """Say whether a PR is a draft.

    Args:
        pull: the PR.

    Returns:
        Whether it is.
    """
    return truth(kinds.Source.PULL, pull, "draft")


def reds_of(texts: Texts, pull: Fields) -> Reds:
    """Say why the failed checks failed, by what their workflows and runs say.

    Args:
        texts: what was read.
        pull: the PR.

    Returns:
        The stale jobs, the failures another repository's file or a secret causes,
        and the failed run of ``check-ready``, by whether it read the PR as it was.
    """
    runs = red_runs(texts.checks)
    found = causes.reds_of(runs, texts.learned, texts.notes, author_of(pull))
    own = ready_runs.failures(joined(kinds.Source.CHECKS, texts.checks), runs)
    since = formed_at(texts.commented) if own else causes.EPOCH
    return dataclasses.replace(
        found,
        recheck=ready_runs.started_before(own, since, True),
        failed_ready=ready_runs.started_before(own, since, False),
    )


def formed_at(commented: Commented) -> datetime.datetime:
    """Say when the newest trusted comment in a form was written or edited.

    Args:
        commented: the comments of a PR, and the access of their authors.

    Returns:
        Its time, the epoch with none.
    """
    writers = vouched(commented.permissions)
    return max(
        (
            moment(kinds.Source.COMMENTS, each, "updated_at")
            for each in joined(kinds.Source.COMMENTS, commented.comments)
            if comment_form(each, writers)
        ),
        default=causes.EPOCH,
    )


def flags_of(texts: Texts, pull: Fields, body: str, gates: Gates) -> Flags:
    """Read what a PR says about itself.

    Args:
        texts: what was read.
        pull: the PR.
        body: its body.
        gates: holds and pressure.

    Returns:
        Its flags.
    """
    labels = labels_of(pull)
    files = files_of(texts.files)
    conflict, behind = standing(pull, texts.rules)
    digests = plan_digests(body)
    return Flags(
        draft=is_draft(pull),
        conflict=conflict,
        held=holder(labels, gates),
        pressed=gates.pressure,
        e2e=needs_e2e(files, labels, texts.checks),
        sections=sections_of(body, digests, branch_of(pull)),
        digests=digests,
        behind=behind,
        gate=gates_of(texts.statuses),
        reds=reds_of(texts, pull),
    )


def subject_of(
    body: str,
    digests: Sequence[str],
    tickets: Sequence[tuple[handles.Ref, str]],
    forms: Sequence[kinds.Form],
) -> s.Subject:
    """Say what a review records of a PR.

    Args:
        body: the PR body.
        digests: the digests of its Plan section.
        tickets: each ticket it fixes and that ticket's text.
        forms: the forms of review comment to write.

    Returns:
        The subject.
    """
    return s.Subject(
        body_digest=text_digest(body),
        plan_digest=digests[0] if digests else "",
        tickets=[(r, ticket_digest(x)) for r, x in tickets],
        forms=forms,
    )


def written_forms(texts: Texts, pull: Fields) -> Sequence[kinds.Form]:
    """Say which forms a review of this PR is written in.

    A draft's review grades the Plan only, which a gate must not take as the
    approval of the head, so a draft is reviewed in the queue's form alone.

    Args:
        texts: what was read.
        pull: the PR.

    Returns:
        The forms, in the order they are written.
    """
    forms = forms_of(texts.statuses)
    return forms[:1] if is_draft(pull) else forms


def threaded(
    commented: Commented,
) -> tuple[Sequence[Event], Sequence[str], Sequence[ReviewNote]]:
    """Read the trusted comments of a PR, its authors' access known.

    Args:
        commented: its comments and the access of their authors.

    Returns:
        The events in order, what each says, and the reviews in order.
    """
    found = joined(kinds.Source.COMMENTS, commented.comments)
    return thread(found, vouched(commented.permissions))


def look(texts: Texts, repo: str, gates: Gates) -> Seen:
    """Read one PR's answers.

    Args:
        texts: what was read.
        repo: ``owner/name``.
        gates: holds and pressure.

    Returns:
        What the parser reads before it names the state.
    """
    pull = one(kinds.Source.PULL, texts.pull)
    body = text_or_empty(kinds.Source.PULL, pull, "body")
    events, said, reviews = threaded(texts.commented)
    digests = plan_digests(body)
    handle = handle_of(pull, body, repo)
    return Seen(
        pr=handle,
        subject=subject_of(body, digests, texts.tickets, written_forms(texts, pull)),
        events=events,
        texts=said,
        reviews=reviews,
        lights=lights_of(texts.checks, texts.statuses),
        flags=flags_of(texts, pull, body, gates),
        refusal=refused_by(texts.statuses),
        blocked=still_open(texts.blockers),
        ready=ready_of(handle, repo, texts.rules, pull),
    )
