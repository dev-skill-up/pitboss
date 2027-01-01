"""What the parser reads of a PR answer before the rest of it is asked for."""

import dataclasses
import re
from collections.abc import Callable, Mapping, Sequence, Set

from . import facet_types as fc
from . import states as s
from . import handles
from . import kinds
from . import prose
from .bad import Bad, Fields
from .fields import PULL_TEXT, one_of, text_of, text_or_empty, truth
from .reading import items, joined, object_at, one, refs_at

MERGEABLE = {
    "clean",
    "dirty",
    "blocked",
    "behind",
    "unstable",
    "has_hooks",
    "draft",
    "unknown",
}


def ref_field(text: str, ref: str, field: str) -> str:
    """Read one field of the head or the base of a PR answer.

    Args:
        text: the answer.
        ref: ``head`` or ``base``.
        field: the field of that object.

    Returns:
        The text, empty when it cannot be read (``pull`` then says why).
    """
    try:
        data = one(kinds.Source.PULL, text)
        side = object_at(kinds.Source.PULL, data, ref)
        return text_of(kinds.Source.PULL, side, field)
    except Bad:
        return ""


def head_of(text: str) -> str:
    """Read the head sha of a PR answer, for the caller to ask for its checks.

    Args:
        text: the answer.

    Returns:
        The sha, empty when it cannot be read.
    """
    return ref_field(text, "head", "sha")


def author_of(pull: Fields) -> str:
    """Read who opened a PR.

    Args:
        pull: the PR.

    Returns:
        Its author's login.
    """
    src = kinds.Source.PULL
    return text_of(src, object_at(src, pull, "user"), "login")


def life_of(pull: Fields) -> fc.Life:
    """Read whether a PR is open, merged or closed unmerged.

    Args:
        pull: the PR.

    Returns:
        The facet.
    """
    src = kinds.Source.PULL
    state = one_of(src, "state", text_of(src, pull, "state"), {"open", "closed"})
    if state == "open":
        return fc.Life.OPEN
    return fc.Life.MERGED if truth(src, pull, "merged") else fc.Life.CLOSED


def queued_by(rules: str) -> bool:
    """Say whether a rule of the base branch is the merge queue.

    Args:
        rules: the rules of the branch, every page.

    Returns:
        Whether one is.
    """
    found = {
        text_of(kinds.Source.RULES, r, "type")
        for r in joined(kinds.Source.RULES, rules)
    }
    return "merge_queue" in found


def in_queue(queue: str) -> bool:
    """Say whether the merge queue has a PR (keyword: merge-queue-entry).

    The queue's own branch of the PR says so where ``auto_merge`` is null.

    Args:
        queue: the PR's merge queue branches, every page.

    Returns:
        Whether it has one.
    """
    found = [
        text_of(kinds.Source.QUEUE, r, "ref") for r in joined(kinds.Source.QUEUE, queue)
    ]
    return bool(found)


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Base:
    """What was read of what a PR's base branch says of it.

    Attributes:
        rules: the rules of the base branch, every page.
        queue: the PR's merge queue branches on it, every page (keyword:
            merge-queue-entry).
    """

    rules: str = "[]"
    queue: str = "[]"


def bound_for_queue(base: Base, pull: Fields) -> bool:
    """Say whether a PR has auto-merge on and the merge queue has no entry of it.

    GitHub does not enqueue a PR whose required check is red (pitboss#660).

    Args:
        base: the rules of the base branch and the PR's merge queue branches.
        pull: the PR.

    Returns:
        Whether auto-merge is on and the PR has no queue branch.
    """
    return pull.get("auto_merge") is not None and not in_queue(base.queue)


def arming_of(base: Base, pull: Fields) -> fc.Arming:
    """Read whether a PR's auto-merge is on, else whether GitHub would turn it on.

    Args:
        base: the rules of the base branch and the PR's merge queue branches.
        pull: the PR.

    Returns:
        The facet; only a ``blocked`` PR is ``UNARMED`` (pitboss#748).
    """
    on = in_queue(base.queue) or pull.get("auto_merge") is not None
    blocked = PULL_TEXT(pull, "mergeable_state") == "blocked"
    off = fc.Arming.UNARMED if blocked else fc.Arming.REFUSED
    return fc.Arming.ARMED if on else off


def merged(pr: handles.Handle, repo: str) -> s.Ready:
    """Name an approved, green PR of a base with no merge queue.

    Args:
        pr: the PR.
        repo: ``owner/name``, which a merge does not need.

    Returns:
        ``Mergeable``.
    """
    return s.Mergeable(pr=pr)


# An approved, green PR by whether its base keeps a merge queue and whether the PR
# is in it or has auto-merge on. With no queue, GitHub's auto-merge merges only once
# what is pending passes, so a green, clean PR is merged (pitboss#663).
READY: Mapping[tuple[bool, bool], Callable[[handles.Handle, str], s.Ready]] = {
    (True, True): lambda pr, repo: s.Queued(pr=pr),
    (True, False): lambda pr, repo: s.Queueable(pr=pr, repo=repo),
    (False, True): merged,
    (False, False): merged,
}


def ready_of(pr: handles.Handle, repo: str, base: Base, pull: Fields) -> s.Ready:
    """Name the state of an approved, green PR by what its base branch requires.

    Args:
        pr: the PR.
        repo: ``owner/name``.
        base: the rules of the base branch and the PR's merge queue branches.
        pull: the PR.

    Returns:
        Its row of ``READY``.
    """
    bound = arming_of(base, pull) is fc.Arming.ARMED
    return READY[(queued_by(base.rules), bound)](pr, repo)


# A gated relock by how its base takes an approved, green PR (``ready_of``): the
# queue's own wait once it has it, else the state of the write that lands it
# (pitboss#709).
LANDING: Mapping[kinds.Tag, Callable[[s.Ready], s.PullState]] = {
    kinds.Tag.QUEUED: lambda ready: ready,
    kinds.Tag.QUEUEABLE: lambda r: s.Plain(tag=kinds.Tag.RELOCK_QUEUEABLE, pr=r.pr),
    kinds.Tag.MERGEABLE: lambda r: s.Relock(pr=r.pr),
}


def landing(ready: s.Ready) -> s.PullState:
    """Name the state of a gated, green relock by how its base takes it.

    Args:
        ready: the state ``ready_of`` names for it.

    Returns:
        Its row of ``LANDING``.
    """
    return LANDING[ready.tag](ready)


def base_of(text: str) -> str:
    """Read the base branch of a PR answer, for the caller to ask for its rules.

    Args:
        text: the answer.

    Returns:
        The branch, empty when it cannot be read.
    """
    return ref_field(text, "base", "ref")


CLOSES = re.compile(r"\b(?:fixes|closes|resolves) ([\w.-]+/[\w.-]+)?#(\d+)", re.I)


def refs(body: str, repo: str) -> Sequence[handles.Ref]:
    """Read the tickets a body says it fixes, not what its code quotes.

    Args:
        body: the PR body.
        repo: ``owner/name`` of the PR, for a bare ``#N``.

    Returns:
        Each ticket once, in the order of its address.
    """
    return refs_at(CLOSES.findall(prose.blanked(body, prose.CODE)), repo)


def refs_of(text: str, repo: str) -> Sequence[handles.Ref]:
    """Read the tickets a PR answer says it fixes, for the caller to read them.

    Args:
        text: the answer.
        repo: ``owner/name``.

    Returns:
        The tickets, none when the answer cannot be read (``pull`` then says why).
    """
    try:
        return refs(
            text_or_empty(kinds.Source.PULL, one(kinds.Source.PULL, text), "body"), repo
        )
    except Bad:
        return []


def body_of(pull: Fields) -> str:
    """Read the body of a PR.

    Args:
        pull: the PR.

    Returns:
        Its body, empty when it has none.
    """
    return text_or_empty(kinds.Source.PULL, pull, "body")


def head_side(pull: Fields) -> Fields:
    """Read the head of a PR.

    Args:
        pull: the PR.

    Returns:
        Its head.
    """
    return object_at(kinds.Source.PULL, pull, "head")


def base_branch(pull: Fields) -> str:
    """Read the base branch of a PR.

    Args:
        pull: the PR.

    Returns:
        Its base branch, empty when the PR does not say.
    """
    side = pull.get("base")
    named = side.get("ref") if isinstance(side, dict) else None
    return named if isinstance(named, str) else ""


def branch_of(pull: Fields) -> str:
    """Read the branch of a PR.

    Args:
        pull: the PR.

    Returns:
        Its branch.
    """
    return PULL_TEXT(head_side(pull), "ref")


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


def is_draft(pull: Fields) -> bool:
    """Say whether a PR is a draft.

    Args:
        pull: the PR.

    Returns:
        Whether it is.
    """
    return truth(kinds.Source.PULL, pull, "draft")


def own_branch(pull: Fields, repo: str) -> str:
    """Read the branch of a PR that is in the repository the PR is for.

    Only a writer of a repository can push a branch to it; anyone can open a PR from
    a fork, whose branch may have any name.

    Args:
        pull: the PR.
        repo: ``owner/name``.

    Returns:
        Its branch, empty for a PR from a fork or from a fork since deleted.
    """
    origin = head_side(pull).get("repo")
    ours = isinstance(origin, dict) and origin.get("full_name") == repo
    return branch_of(pull) if ours else ""


# A branch behind its base by whether the base keeps a merge queue and whether the
# queue does not take the PR (pitboss#716).
BEHIND_UNDER: Mapping[tuple[bool, bool], fc.Base] = {
    (False, False): fc.Base.BEHIND,
    (False, True): fc.Base.BEHIND,
    (True, False): fc.Base.CURRENT,
    (True, True): fc.Base.STALLED,
}


def standing(pull: Fields, base: Base, failed: bool) -> tuple[bool, fc.Base]:
    """Say whether a PR conflicts with its base, or is behind it where that matters.

    A merge queue brings a branch up to date itself, so a PR under one is not
    behind, unless the queue does not take it: a required check failed at its head
    and the queue has no branch of it (pitboss#660, #716).

    Args:
        pull: the PR.
        base: the rules of its base branch and the PR's merge queue branches.
        failed: whether a check the base requires, but ``check-ready``, failed at
            its head (``check-ready``'s own failure is run again, pitboss#660).

    Returns:
        Whether it conflicts, and whether it is behind.
    """
    state = PULL_TEXT(pull, "mergeable_state")
    how = one_of(kinds.Source.PULL, "mergeable_state", state, MERGEABLE)
    stalled = failed and not in_queue(base.queue)
    behind = BEHIND_UNDER[(queued_by(base.rules), stalled)]
    answers = {"dirty": (True, fc.Base.CURRENT), "behind": (False, behind)}
    return answers.get(how, (False, fc.Base.CURRENT))
