"""``# unpinned: <reason>`` accepts a line and is listed (keyword: lint-pins).

An exception with no reason, or one that exempts nothing, is a finding.
"""

import unittest

from hamcrest import assert_that, equal_to

from .pinstexts import block, run, steps
from .pinsasserts import assert_listed, assert_refused
from .pinsworld import one

ABOVE = "      # unpinned: the newest emulator\n"
LISTED = {
    "exception-inline": (run("npm install # unpinned: the lock is made here"), 4),
    "exception-above-run": (steps(ABOVE + "      - run: npm install"), 4),
    "exception-comment-between": (
        steps(ABOVE + "      # more about why\n      - run: npm install"),
        4,
    ),
    "exception-uses": (
        steps(
            "      # unpinned: pinned by the caller\n      - uses: actions/checkout@v4"
        ),
        4,
    ),
    "exception-uses-inline": (
        steps("      - uses: actions/checkout@v4 # unpinned: a tag on purpose"),
        4,
    ),
    "exception-block": (
        block(
            "          # unpinned: the tool has no checksum\n"
            "          curl -fsSLo t https://example.com/t"
        ),
        6,
    ),
    "exception-above-and-inline": (
        steps(ABOVE + "      - run: npm install # unpinned: never read"),
        4,
    ),
}
REASONS = {
    "exception-inline": "the lock is made here",
    "exception-uses": "pinned by the caller",
    "exception-uses-inline": "a tag on purpose",
    "exception-block": "the tool has no checksum",
}
REFUSED = {
    "exception-unused": (run("npm ci # unpinned: nothing to exempt"), "exempts", 4),
    "exception-unused-above": (
        steps("      # unpinned: nothing to exempt\n      - run: npm ci"),
        "exempts nothing",
        4,
    ),
    "exception-unused-blank": (
        steps("      # unpinned: nothing to exempt\n\n      - run: npm install"),
        "exempts nothing",
        4,
    ),
    "exception-unused-last": (
        steps("      # unpinned: nothing to exempt"),
        "exempts nothing",
        4,
    ),
    "exception-two-lines-above": (
        steps(
            "      # unpinned: only the next line\n      - name: x\n"
            "        run: npm install"
        ),
        "use npm ci",
        6,
    ),
    "exception-no-reason": (run("npm install # unpinned:"), "needs a reason", 4),
    "exception-blank-reason": (
        steps("      # unpinned:   \n      - run: npm install"),
        "needs a reason",
        4,
    ),
    "exception-other-comment": (run("npm install # because"), "use npm ci", 4),
    "exception-spelled": (run("npm install # unpinned reason"), "use npm ci", 4),
    "exception-replaced": (
        steps("      # unpinned: first\n      # unpinned: second\n      - run: x"),
        "exempts nothing",
        4,
    ),
}


class TestExceptions(unittest.TestCase):
    """Each exception is a decision somebody wrote, listed on standard output."""

    def test_an_exception_on_or_above_the_line_is_listed(self) -> None:
        """An exception on or above the line is listed."""
        for case, (text, line) in LISTED.items():
            with self.subTest(case):
                reason = REASONS.get(case, "the newest emulator")
                assert_listed(one(text), f"w.yml:{line}", reason)

    def test_an_exception_with_no_reason_or_that_exempts_nothing_fails(self) -> None:
        """An exception with no reason or that exempts nothing fails."""
        for case, (text, saying, line) in REFUSED.items():
            with self.subTest(case):
                assert_refused(one(text), saying, f"w.yml:{line}")

    def test_two_exceptions_are_each_listed(self) -> None:
        """Two exceptions are each listed."""
        linted = one(
            steps(
                "      - run: npm install # unpinned: a\n"
                "      - run: npm install # unpinned: b"
            )
        )
        expected = ["w.yml:4: unpinned: a", "w.yml:5: unpinned: b"]
        assert_that((linted.status, linted.out), equal_to((0, expected)))

    def test_a_reasonless_exception_on_a_refused_line_says_both(self) -> None:
        """A reasonless exception on a refused line says both."""
        linted = one(run("npm install # unpinned:"))
        assert_refused(linted, "use npm ci", "w.yml:4")
        assert_refused(linted, "needs a reason", "w.yml:4")
