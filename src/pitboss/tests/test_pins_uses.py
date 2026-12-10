"""``uses:`` is pinned at a full commit with a version comment (keyword: lint-pins)."""

import unittest

from hamcrest import assert_that, equal_to, has_item

from .pinstexts import SHA, steps
from .pinsasserts import Line, assert_clean, assert_refused, clean, each, refused_at
from .pinsworld import lint, one, planted

PROTOTYPE = "bats-lang/repository-prototype/.github/workflows"
CHECK = f"""jobs:
  check:
    uses: {PROTOTYPE}/canonical-files-check.yml@{SHA} # repository-prototype main"""
RELOCK = f"""jobs:
  relock:
    uses: {PROTOTYPE}/relock-pins.yml@{SHA} # repository-prototype main 11d5960
    with:
      workflow-pins: |
        {PROTOTYPE}/relock-pins.yml"""
LISTED = RELOCK + f"\n        {PROTOTYPE}/canonical-files-check.yml"
COPIED = RELOCK + f"""
      pin-copies: |
        {PROTOTYPE}/canonical-files-check.yml tools-ref"""
PASSING = {
    "pinned": steps(f"      - uses: actions/checkout@{SHA} # v4"),
    "pinned-subpath": steps(
        f"      - uses: bats-lang/bats/.github/actions/setup@{SHA} # setup"
    ),
    "pinned-workflow": f"    uses: {PROTOTYPE}/relock-pins.yml@{SHA} # main",
    "local": steps("      - uses: ./.github/actions/setup"),
    "local-no-dash": "        uses: ./local",
    "quoted": steps(f'      - uses: "actions/checkout@{SHA}" # v4'),
    "single-quoted": steps(f"      - uses: 'actions/checkout@{SHA}' # v4"),
    "crlf": steps(f"      - uses: actions/checkout@{SHA} # v4\r"),
    "comment-text": steps("      # uses: actions/checkout@v4"),
    "other-key": steps("      - name: uses: actions/checkout@v4"),
    "key-in-text": steps("      - run: echo uses: x"),
    "two-pinned": steps(
        f"      - uses: actions/checkout@{SHA} # v4\n"
        f"      - uses: actions/setup-node@{SHA} # v4"
    ),
    "empty": "",
}
UNPINNED = {
    "tag": "actions/checkout@v4",
    "branch": "actions/checkout@main # main",
    "short": "actions/checkout@11d5960 # v4",
    "upper": f"actions/checkout@{SHA.upper()} # v4",
    "long": f"actions/checkout@{SHA}0 # v4",
    "not-hex": f"actions/checkout@{SHA[:-1]}g # v4",
    "no-ref": "actions/checkout # v4",
    "no-owner": f"checkout@{SHA} # v4",
    "docker": "docker://alpine:3 # x",
    "empty-value": "# v4",
    "hash-in-value": f"actions/checkout@{SHA}#v4",
}
UNCOMMENTED = {
    "no-comment": f"actions/checkout@{SHA}",
    "empty-comment": f"actions/checkout@{SHA} #",
    "blank-comment": f"actions/checkout@{SHA} #   ",
}


def uses_line(value: str) -> Line:
    """Put a value after a step's ``- uses:``.

    Args:
        value: the value.

    Returns:
        The workflow and the line of the value.
    """
    return steps("      - uses: " + value), 4


class TestUses(unittest.TestCase):
    """The rule of ``uses:``."""

    def test_pinned_and_local_uses_pass(self) -> None:
        """Pinned and local uses pass."""
        each(self, PASSING, clean)

    def test_uses_not_at_a_full_commit_is_refused(self) -> None:
        """Uses not at a full commit is refused."""
        refused = refused_at("is not pinned")
        each(self, UNPINNED, lambda value: refused(uses_line(value)))

    def test_uses_with_no_version_comment_is_refused(self) -> None:
        """Uses with no version comment is refused."""
        refused = refused_at("has no comment saying which version")
        each(self, UNCOMMENTED, lambda value: refused(uses_line(value)))

    def test_a_second_uses_and_a_workflow_tag_are_named_at_their_line(self) -> None:
        """A second uses and a workflow tag are named at their line."""
        second = steps("      - uses: ./local\n      - uses: actions/setup-node@v4")
        assert_refused(one(second), "is not pinned", "w.yml:5")
        tag = f"    uses: {PROTOTYPE}/relock-pins.yml@main"
        assert_refused(one(tag), "is not pinned", "w.yml:1")

    def test_each_refused_value_is_named(self) -> None:
        """Each refused value is named."""
        linted = one(steps("      - uses: a/b@v1\n      - uses: c/d@v2 # x"))
        for at, value in (("4", "a/b@v1"), ("5", "c/d@v2")):
            with self.subTest(value):
                assert_that(
                    linted.err,
                    has_item(
                        f"w.yml:{at}: uses '{value}' is not pinned: name the "
                        "repository at a full commit SHA (40 lowercase hex digits)"
                    ),
                )


class TestRelockPins(unittest.TestCase):
    """A bats-lang pin by commit is listed in the relock caller's ``workflow-pins``."""

    def test_a_pin_in_no_workflow_pins_is_refused(self) -> None:
        """A pin in no workflow pins is refused."""
        with planted(
            {"unlisted/check.yml": CHECK, "unlisted/relock.yml": COPIED}
        ) as at:
            linted = lint(at, ["unlisted/check.yml", "unlisted/relock.yml"])
        assert_that(
            linted.err,
            equal_to(
                [
                    f"unlisted/check.yml:3: uses '{PROTOTYPE}/"
                    "canonical-files-check.yml'"
                    " is pinned by commit and is in no workflow-pins list of the"
                    " relock caller (relock.yml): the daily relock never moves it"
                ]
            ),
        )
        assert_that(linted.status, equal_to(1))

    def test_a_listed_pin_passes(self) -> None:
        """A listed pin passes."""
        with planted({"listed/check.yml": CHECK, "listed/relock.yml": LISTED}) as at:
            assert_clean(lint(at, ["listed/check.yml", "listed/relock.yml"]))

    def test_no_relock_caller_among_the_files_is_no_rule(self) -> None:
        """No relock caller among the files is no rule."""
        assert_clean(one(CHECK))

    def test_an_unreadable_relock_caller_is_no_rule(self) -> None:
        """An unreadable relock caller is no rule."""
        with planted({"check.yml": CHECK, "relock.yml/x": ""}) as at:
            linted = lint(at, ["check.yml", "relock.yml"])
        assert_that(
            (linted.status, linted.err),
            equal_to((2, ["error: pitboss lint pins: cannot read relock.yml"])),
        )

    def test_a_pin_of_another_owner_is_not_asked_for(self) -> None:
        """A pin of another owner is not asked for."""
        other = f"    uses: actions/checkout@{SHA} # v4"
        with planted({"check.yml": other, "relock.yml": RELOCK}) as at:
            assert_clean(lint(at, ["check.yml", "relock.yml"]))
