"""The lines a form records: the Plan's and the body's digests, a gate's head."""

import re

from .bad import Bad
from .kinds import Source

HEX = re.compile(r"[0-9a-f]+")


PLAN_DIGEST = re.compile(r"^Plan[ -]digest: (.*?)\s*$", re.M)


BODY_DIGEST = re.compile(r"^Body: ([0-9a-f]+)\s*$", re.M)


GATE_REVIEWED = re.compile(r"^Reviewed: ([0-9a-f]{40})$", re.M)


def checked_plan(text: str) -> str:
    """Read the digest of the Plan a plan check was made of.

    Args:
        text: the comment.

    Returns:
        The digest, empty when the check records none.
    """
    found = PLAN_DIGEST.search(text)
    return found.group(1) if found else ""


def recorded_plan(text: str) -> str:
    """Read the digest of the Plan a review was made of.

    Args:
        text: the comment.

    Returns:
        The digest, empty when the review records none.

    Raises:
        Bad: when it is not hexadecimal.
    """
    digest = checked_plan(text)
    if digest and not HEX.fullmatch(digest):
        raise Bad(Source.COMMENTS, "Plan-digest", digest)
    return digest


def read_body(text: str) -> str:
    """Read the digest of the body a review or a ruling was made of.

    Args:
        text: the comment.

    Returns:
        The digest, empty when the comment records none.
    """
    found = BODY_DIGEST.search(text)
    return found.group(1) if found else ""


def gate_head(text: str) -> str:
    """Read the head a review in the form of a gate names.

    Args:
        text: the comment.

    Returns:
        The head, empty when no line names it.
    """
    found = GATE_REVIEWED.search(text)
    return found.group(1) if found else ""
