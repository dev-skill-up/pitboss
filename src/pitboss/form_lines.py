"""The first lines of each comment form, as pitboss writes them (``composed``).

A comment is a form only when its first lines are these, or the lines the old
tooling wrote; one that starts with a form's words and is not is an ordinary
comment (pitboss#625, pitboss#597). A plan check's value and a gate's verdict
are read after these lines, by the form's reader in ``thread``.
"""

import re

SHA = "[0-9a-f]{7,40}"
GRADE_WORDS = r"(approved|changes needed)(?:\s*(?:\(.*\)|[,;:.].*))?"
END = r"[ \t]*(?:\n|\Z)"


def at_head(words: str) -> re.Pattern[str]:
    """Make the first line of a form that names the head it was written at.

    Args:
        words: what the line says before the head.

    Returns:
        The line: the words, `` at head ``, the head and a full stop.
    """
    return re.compile(rf"{words} at head (?P<sha>{SHA})\.{END}")


REVIEW = re.compile(
    rf"Independent review \([^\n]*\) of head (?P<sha>{SHA}): (?P<said>{GRADE_WORDS})"
    rf"{END}"
)
OLD_REVIEW = re.compile(
    rf"Verdict: (?P<said>{GRADE_WORDS})\.? Reviewed head (?P<sha>{SHA})\.?{END}"
)
RULING = at_head("Opus ruling")
OLD_RULING = re.compile(r"Opus ruling\nRuling: ")
STEPS_DONE = at_head("Ruling steps done")
PLAN_CHECK = re.compile(r"Plan check\nPlan check:")
GATE = re.compile(rf"## Adversarial review\n(?:[^\n]*\n)*?Reviewed: {SHA}{END}")
