"""What the parser reads of a PR before it names the state."""

import dataclasses
import datetime
from collections.abc import Sequence, Set

from . import facet_types as fc
from . import states as s
from . import handles, kinds
from .handles import Failed, Job, Reds
from .bodies import Sectioned, sections_of
from .digests import plan_digests, text_digest
from .bad import Fields
from . import causes, pulls, ready_runs
from .changes import added_of, files_of
from .fields import PULL_TEXT, moment, text_or_empty, whole
from .reading import joined, one
from .blocking import still_open
from .gates import Gates as Gates, holder
from .lights import (
    Light,
    e2e_succeeded,
    forms_of,
    gates_of,
    lights_of,
    red_runs,
    refused_by,
)
from .required import required_of
from .pulls import (
    author_of,
    base_branch,
    branch_of,
    head_side,
    ready_of,
    refs,
    standing,
)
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
        base: the rules of its base branch and its merge queue branches.
        blockers: each item it waits for, with that item's answer.
        tickets: the text of each ticket its body fixes.
        failed: what was read of why its head's checks failed.
    """

    pull: str
    commented: Commented
    checks: str
    files: str
    statuses: str = "[]"
    base: pulls.Base = pulls.Base()
    blockers: Sequence[tuple[handles.Ref, str]] = ()
    tickets: Sequence[tuple[handles.Ref, str]] = ()
    failed: Failed = Failed()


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
        hold: what holds its writes; the runner pressure does not hold the undraft.
        e2e: whether it changes e2e files, has no e2e label and no e2e run of the
            head succeeded.
        sections: the sections the body has, and whether it is the relock's.
        digests: the Plan digests a review may record.
        base: whether its rules require it to be up to date with a base it is
            behind, and whether the merge queue leaves it so (pitboss#716).
        gate: what the gate statuses of the head say, empty with none.
        reds: why the failed checks failed, by what their workflows read.
        arming: whether its auto-merge is on.
    """

    draft: bool
    conflict: bool
    hold: fc.Hold
    e2e: bool
    sections: Sectioned
    digests: Sequence[str]
    base: fc.Base
    gate: str
    reds: Reds
    arming: fc.Arming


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
        base=base_branch(pull),
    )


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


def reds_of(texts: Texts, pull: Fields) -> Reds:
    """Say why the failed checks failed, by what their workflows and runs say.

    Args:
        texts: what was read.
        pull: the PR.

    Returns:
        The stale jobs, the failures another repository's file or a secret causes,
        the failed run of ``check-ready`` by whether it read the PR as it was, and
        the jobs that ended with no verdict; those of a done workflow run and the
        early ``check-ready`` are run again, and so is every failed ``check-ready``
        of a PR bound for the merge queue (pitboss#660).
    """
    runs = red_runs(texts.checks)
    every = joined(kinds.Source.CHECKS, texts.checks)
    read = texts.failed
    ended, lasting = causes.unfinished(runs, read.notes)
    found = causes.reds_of(lasting, read.learned, read.notes, author_of(pull))
    own = ready_runs.failures(every, lasting)
    early, late, queued = ready_split(texts, pull, own)
    return dataclasses.replace(
        found,
        recheck=[*early, *ready_runs.rerun(every, ended)],
        failed_ready=late,
        queued=queued,
        unfinished=ready_runs.jobs_of(ended),
        again=causes.again(runs, read.dispatched),
    )


def ready_split(
    texts: Texts, pull: Fields, own: Sequence[Fields]
) -> tuple[Sequence[Job], Sequence[Job], Sequence[Job]]:
    """Split the failed runs of ``check-ready`` by whether they read the PR as it was.

    Args:
        texts: what was read.
        pull: the PR.
        own: the failed runs of ``check-ready``.

    Returns:
        The jobs that started before the newest trusted comment in a form, written
        or edited, or before the newest other check passed (pitboss#742),
        and the others; every job is the first for a PR bound for the merge queue
        (pitboss#660); and the jobs of a PR bound for it.
    """
    greened = ready_runs.greened_at(texts.checks, red_runs(texts.checks))
    bound = pulls.bound_for_queue(texts.base, pull)
    since = ready_runs.read_until(max(formed_at(texts.commented), greened), bound)
    return (
        ready_runs.started_before(own, since, True),
        ready_runs.started_before(own, since, False),
        ready_runs.bound_jobs(own, bound),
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


def required_red(texts: Texts) -> bool:
    """Say whether a check the base requires, but ``check-ready``, failed at the head.

    Args:
        texts: what was read.

    Returns:
        Whether one did.
    """
    required = required_of(texts.base.rules) - {ready_runs.OWN}
    lights = lights_of(texts.checks, texts.statuses)
    return any(x is Light.RED and n in required for n, x in lights)


def flags_of(texts: Texts, pull: Fields, repo: str, gates: Gates) -> Flags:
    """Read what a PR says about itself.

    Args:
        texts: what was read.
        pull: the PR.
        repo: ``owner/name`` the PR is for.
        gates: holds and pressure.

    Returns:
        Its flags.
    """
    labels = pulls.labels_of(pull)
    conflict, base = standing(pull, texts.base, required_red(texts))
    body = text_or_empty(kinds.Source.PULL, pull, "body")
    digests = plan_digests(body)
    return Flags(
        draft=pulls.is_draft(pull),
        conflict=conflict,
        hold=holder(labels, gates),
        e2e=needs_e2e(files_of(texts.files), labels, texts.checks),
        sections=sections_of(body, digests, pulls.own_branch(pull, repo)),
        digests=digests,
        base=base,
        gate=gates_of(texts.statuses),
        reds=reds_of(texts, pull),
        arming=pulls.arming_of(texts.base, pull),
    )


def subject_of(
    body: str, digests: Sequence[str], texts: Texts, pull: Fields
) -> s.Subject:
    """Say what a review records of a PR.

    Args:
        body: the PR body.
        digests: the digests of its Plan section.
        texts: what was read: the tickets it fixes and the files it changes.
        pull: the PR.

    Returns:
        The subject.
    """
    return s.Subject(
        body_digest=text_digest(body),
        plan_digest=digests[0] if digests else "",
        tickets=[(r, ticket_digest(x)) for r, x in texts.tickets],
        markup=added_of(texts.files),
        forms=written_forms(texts, pull),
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
    forms = forms_of(texts.statuses, required_of(texts.base.rules))
    return forms[:1] if pulls.is_draft(pull) else forms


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
        subject=subject_of(body, digests, texts, pull),
        events=events,
        texts=said,
        reviews=reviews,
        lights=lights_of(texts.checks, texts.statuses, required_of(texts.base.rules)),
        flags=flags_of(texts, pull, repo, gates),
        refusal=refused_by(texts.statuses),
        blocked=still_open(texts.blockers),
        ready=ready_of(handle, repo, texts.base, pull),
    )


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Dossier:
    """A PR as read, with its facets.

    Attributes:
        seen: what was read of it.
        facets: its facets.
    """

    seen: Seen
    facets: fc.Facets
