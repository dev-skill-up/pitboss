"""What the parser reads of a PR answer before the rest of it is asked for."""

from . import states as s
from .bad import Bad, Fields
from .fields import text_of
from .reading import joined, object_of, one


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
        data = one(s.Source.PULL, text)
        side = object_of(s.Source.PULL, ref, data.get(ref))
        return text_of(s.Source.PULL, side, field)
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


def queued_by(rules: str) -> bool:
    """Say whether a rule of the base branch is the merge queue.

    Args:
        rules: the rules of the branch, every page.

    Returns:
        Whether one is.
    """
    found = {text_of(s.Source.RULES, r, "type") for r in joined(s.Source.RULES, rules)}
    return "merge_queue" in found


def ready_of(pr: s.Handle, repo: str, rules: str, pull: Fields) -> s.Ready:
    """Name the state of an approved, green PR by what its base branch requires.

    Args:
        pr: the PR.
        repo: ``owner/name``.
        rules: the rules of the base branch, every page.
        pull: the PR.

    Returns:
        ``Queued`` when the PR has auto-merge enabled, ``Queueable`` when a rule is
        the merge queue, else ``Mergeable``.
    """
    if pull.get("auto_merge") is not None:
        return s.Queued(pr=pr)
    if queued_by(rules):
        return s.Queueable(pr=pr, repo=repo)
    return s.Mergeable(pr=pr)


def base_of(text: str) -> str:
    """Read the base branch of a PR answer, for the caller to ask for its rules.

    Args:
        text: the answer.

    Returns:
        The branch, empty when it cannot be read.
    """
    return ref_field(text, "base", "ref")
