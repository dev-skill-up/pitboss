"""A relock PR is a state of its own: pitboss asks it for no Plan or Execution.

It is that state only when it is clean, current and has no failed check
(pitboss#605): a conflict, a base it is behind and a failure are read as for any PR.
"""

import unittest

from hamcrest import assert_that, equal_to

from pitboss import briefs, kinds, parse
from pitboss import states as s
from pitboss.kinds import Action as Verb, Tag
from pitboss import machine

from . import patterns as pat
from . import world

# bats-lang/xml-tree#77 as GitHub answered it on 2026-12-01 (pitboss#583).
BODY = (
    "The daily relock (bats-lang/repository-prototype#269): the packages"
    " relocked against the newest `bats-lang/repository-prototype`, and"
    " the CI pins moved to their newest.\n"
    "\n"
    "### Packages (`bats.lock`)\n"
    "\n"
    "No package moved.\n"
    "\n"
    "### Compiler (`.github/bats-version`)\n"
    "\n"
    "`a7573acfad61d63cbe27cb68c18e997e7564fa98` →"
    " `beea2e7268f70d3fe490fd2a10b4f61c53a5e949`"
    " ([changes](https://github.com/bats-lang/bats/compare/a7573acfad61d63c"
    "be27cb68c18e997e7564fa98...beea2e7268f70d3fe490fd2a10b4f61c53a5e949))\n"
    "\n"
    "### Package repository (`.github/repository-version`)\n"
    "\n"
    "`6f82eab9fdb5251a1505b04ae76d68e5612295f9` →"
    " `2c1ee072464c01f2c47d8fe2f380e9b3c58751d4`"
    " ([changes](https://github.com/bats-lang/repository-prototype/compare/"
    "6f82eab9fdb5251a1505b04ae76d68e5612295f9...2c1ee072464c01f2c47d8fe2f38"
    "0e9b3c58751d4))\n"
    "\n"
    "### Workflows\n"
    "\n"
    "- `bats-lang/repository-prototype/.github/workflows/publish.yml`:"
    " `6f82eab9fdb5251a1505b04ae76d68e5612295f9` →"
    " `2c1ee072464c01f2c47d8fe2f380e9b3c58751d4`"
    " ([changes](https://github.com/bats-lang/repository-prototype/compare/"
    "6f82eab9fdb5251a1505b04ae76d68e5612295f9...2c1ee072464c01f2c47d8fe2f38"
    "0e9b3c58751d4))\n"
    "-"
    " `bats-lang/repository-prototype/.github/workflows/package-check.yml`:"
    " `6f82eab9fdb5251a1505b04ae76d68e5612295f9` →"
    " `2c1ee072464c01f2c47d8fe2f380e9b3c58751d4`"
    " ([changes](https://github.com/bats-lang/repository-prototype/compare/"
    "6f82eab9fdb5251a1505b04ae76d68e5612295f9...2c1ee072464c01f2c47d8fe2f38"
    "0e9b3c58751d4))\n"
    "- `bats-lang/repository-prototype/.github/workflows/relock-pins.yml`:"
    " `6f82eab9fdb5251a1505b04ae76d68e5612295f9` →"
    " `2c1ee072464c01f2c47d8fe2f380e9b3c58751d4`"
    " ([changes](https://github.com/bats-lang/repository-prototype/compare/"
    "6f82eab9fdb5251a1505b04ae76d68e5612295f9...2c1ee072464c01f2c47d8fe2f38"
    "0e9b3c58751d4))\n"
    "\n"
    "If a check here fails, a newer version broke this project: fix it on"
    " this branch (or in a pull request of its own that commits the pins),"
    " and main stays green meanwhile.\n"
)
BRANCH = "relock/2026-11-30"
HEAD = "4aaf27c3b1462688026c68db45e10de9eb7a6e7b"
# A red lint status older than the newest check run is outdated (test_stale).
OLDER = "2026-11-25T15:58:22Z"
NEWER = "2026-11-29T17:11:20Z"


def xml_tree_77(**over: object) -> s.PullState | kinds.Unparseable:
    """Parse xml-tree#77, its fields replaced where said.

    Args:
        **over: fields of the PR to replace.

    Returns:
        The state.
    """
    head = {"sha": HEAD, "ref": over.pop("branch", BRANCH)}
    fields = {"number": 77, "body": BODY, "head": head, **over}
    return parse.pull(world.pull_texts(**fields), "bats-lang/xml-tree", 77)


class TestRelock(unittest.TestCase):
    """A relock PR."""

    def test_the_real_relock_pr_asks_for_no_sections(self) -> None:
        """xml-tree#77 is a relock PR: its review is bats pins-check."""
        found = xml_tree_77()
        said = (
            "PR #77: a relock PR: run `bats pins-check` on it and merge it when "
            "that prints OK"
        )
        assert_that(briefs.brief(found), equal_to(said))
        assert_that(machine.next_rule(found).do, equal_to(Verb.MERGE_RELOCK))

    def test_a_relock_needs_both_its_branch_and_its_body(self) -> None:
        """Another branch, or another body, is an ordinary PR without sections."""
        said = "PR #77: add the sections Plan, Execution to the body"
        for over in ({"branch": "worker/77"}, {"body": "The relock, by hand."}):
            with self.subTest(over=over):
                assert_that(briefs.brief(xml_tree_77(**over)), equal_to(said))

    def test_a_relock_meets_the_tree_base_and_failure_stages(self) -> None:
        """A relock PR in conflict, behind, red or outdated is that state (#605).

        bats-lang/bats#700 was in conflict and bats-lang/quire#1354 red and behind,
        and both were read as a relock PR.
        """
        red = [("canonical-files", "completed", "failure")]
        done = {"status": "completed", "conclusion": "success"}
        ran = {"id": 1, "name": "ci", "check_suite": {"id": 1}, **done}
        lint = pat.status_row("guidelines-lint", "failure", updated_at=OLDER)
        stale: dict[str, object] = {
            "checks": pat.slurp_rows("check_runs", ran | {"completed_at": NEWER}),
            "statuses": pat.slurp_statuses(lint),
        }
        cases: list[tuple[dict[str, object], Tag]] = [
            ({"mergeable_state": "dirty"}, Tag.CONFLICT),
            ({"mergeable_state": "behind"}, Tag.BEHIND),
            ({"run": red}, Tag.CHECK_RED),
            (stale, Tag.OUTDATED),
            ({"run": [("ci", "in_progress", None)]}, Tag.CHECKS_PENDING),
            ({"labels": [{"name": "hold"}]}, Tag.HELD),
            ({}, Tag.RELOCK),
        ]
        for over, tag in cases:
            with self.subTest(tag=tag):
                assert_that(xml_tree_77(**over).tag, equal_to(tag))
