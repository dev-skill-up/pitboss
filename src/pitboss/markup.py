"""No line is added to a .md or .rst file (keyword: markup-lines, pitboss#343, #635).

The owner's rule: lines are only removed from the Markdown and reStructuredText
files. The parser reads, of the files a PR changes, each ``.md`` or ``.rst`` file
(in any case) that the diff adds lines to (``changes.added_of``); an action that
approves the PR (a plan check that passes the Plan, a review that approves) is
refused while there is one, naming each file and its count (``approvals``), and
an approval already posted on such a head is no approval (``facets.review_of``):
both ask ``held``. A refusal, or a review that asks for changes, is written as
ever, and a diff that only removes lines is checked as any other. The briefs of
the worker and of the reviews say ``RULE``.
"""

from collections.abc import Sequence

SUFFIXES = (".md", ".rst")
RULE = "add no line to a .md or .rst file, only remove lines (markup-lines)"


def said(added: Sequence[tuple[str, int]]) -> str:
    """Say why an approval is refused.

    Args:
        added: each .md or .rst file the diff adds lines to, and how many.

    Returns:
        One line naming each file and its count, then the rule.
    """
    each = "; ".join(
        f"`{name}` gets {n} added line{'' if n == 1 else 's'}" for name, n in added
    )
    return f"markup-lines: {each}; {RULE}"


def held(added: Sequence[tuple[str, int]], approving: bool) -> bool:
    """Say whether the rule holds back an approval.

    Args:
        added: each .md or .rst file the diff adds lines to, and how many.
        approving: whether the review or the plan check approves.

    Returns:
        Whether it approves a diff that adds such a line.
    """
    return approving and bool(added)
