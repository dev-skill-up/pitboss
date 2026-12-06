"""The lines a form records: a plan check's digest and a gate review's head."""

import re

PLAN_DIGEST = re.compile(r"^Plan[ -]digest: (.*?)\s*$", re.M)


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


def gate_head(text: str) -> str:
    """Read the head a review in the form of a gate names.

    Args:
        text: the comment.

    Returns:
        The head, empty when no line names it.
    """
    found = GATE_REVIEWED.search(text)
    return found.group(1) if found else ""
