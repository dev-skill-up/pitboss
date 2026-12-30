"""What the pull request API stores for a body."""

import re

# What the pull request API stored for what it matches, inside a fence.
REWRITTEN = (
    (re.compile("<link"), "`` &lt;link ``"),
    (re.compile("<Source\\.COMMENTS: 3>"), "`` &lt;Source.COMMENTS: 3&gt; ``"),
    (re.compile("^r(?=echeck\\b)", re.MULTILINE), "\u00b7r\u00b7"),
    (re.compile("@d(ependabot r)(?=ebase|ecreate)"), "\u00b7@\u00b7d\u00b7\\1\u00b7"),
    (re.compile("https?://\\S{124,}"), "`` \\g<0> ``"),
    (re.compile("!(?=\\[)"), ""),
)
# What it stored for each character it changed.
STORED = {0x1B: "^[", 0xA0: " ", 0xFEFF: None}


def stored(body: str) -> str:
    """Store a body as the pull request API stored these (keyword: stored-as-is).

    U+00A0 is quire#1512's and ``<link`` quire#1506's (its escaped form as
    quire#1356 holds it), the enum's repr and U+001B pitboss#707's, ``recheck`` and
    the long run from an address quire#1429's, U+FEFF bats#792's, the command to
    Dependabot quire#1381's. The opener of a Markdown image, ``![``, lost its
    exclamation mark in the lookahead of pitboss#756 and the lookbehind of
    pitboss#777; with no bracket after the mark, the lookahead of pitboss#270 and
    both groups in pitboss#778 were stored as written.

    Args:
        body: the body written.

    Returns:
        The body read back.
    """
    for changed, form in REWRITTEN:
        body = changed.sub(form, body)
    return body.translate(STORED)
