"""A PR the publish workflow opened is merged on green, not given a push (pitboss#663).

bats-lang/repository-prototype#1002 (real, ``data/``) at its head
4e88415069e062712f163216eb7a7a9ae6156d9c, as GitHub answered on 2026-12-10 after it
merged: opened at 01:58:33Z by the publish workflow (``.github/workflows/publish.yml``
of repository-prototype, on the branch ``publish/<archive>`` with the body
``Published by CI from <owner>/<repo>@<sha>.``, by a token of the user ``moshez``, so
its author is no bot), auto-merge enabled at 01:58:35Z, its three checks green, no
required check on main. What changed with the merge is put back: the PR open and
unmerged, ``mergeable`` true and ``mergeable_state`` clean, and auto-merge as it was
(enabled until 02:47:34Z, disabled after). ``pitboss check-ready`` read it at 02:46Z as
NO_SECTIONS -> PUSH, which no worker takes, so nothing merged it.
"""

import json
import unittest

from hamcrest import assert_that, equal_to

from pitboss import census, cli, hub, parse
from pitboss import facet_types as fc

from .cliworld import run
from .readyworld import Case, Runs, answers
from .real import first_row, pull_field, read_answers

PR = read_answers("bats-lang/repository-prototype", 1002)
RUNS: Runs = tuple(
    (str(x["name"]), str(x["status"]), str(x["conclusion"]))
    for x in json.loads(PR.answers["check-runs"])[0]["check_runs"]
)
OPEN = {
    "state": "open",
    "merged": False,
    "merged_at": None,
    "merged_by": None,
    "closed_at": None,
    "mergeable": True,
    "mergeable_state": "clean",
}
ARMED = {
    **OPEN,
    "auto_merge": {
        "enabled_by": first_row(PR, "pull")["user"],
        "merge_method": "merge",
        "commit_title": None,
        "commit_message": None,
    },
}


def census_line(pull: dict[str, object], sight: fc.Sight) -> str:
    """Read rp#1002 as it was with one sight, and say it as ``census`` does.

    Args:
        pull: the fields put back.
        sight: what of it is looked at.

    Returns:
        Its state and the action the machine takes.
    """
    call = answers(Case(pr=PR, pull=pull, checks=RUNS))
    texts = hub.fetch(call, PR.repo, PR.number)
    state = parse.pull(texts, PR.repo, PR.number, parse.Gates(sight=sight))
    return census.line(PR.repo, state)


class TestPublished(unittest.TestCase):
    """The publish workflow's PR is read by its checks alone."""

    def test_recorded(self) -> None:
        """The answers are rp#1002's: its branch, body and head."""
        found = [pull_field(PR, "body"), first_row(PR, "pull")["head"]]
        body = "Published by CI from bats-lang/bridge@" + (
            "1e490e7a06c67ea16e398d2b6a4f85b942171ebd."
        )
        assert_that(found[0], equal_to(body))
        head = found[1]
        assert isinstance(head, dict)
        assert_that(
            (head["ref"], head["sha"]),
            equal_to(
                (
                    "publish/wasm.bats-packages.dev_bridge_2026.12.10.7041",
                    "4e88415069e062712f163216eb7a7a9ae6156d9c",
                )
            ),
        )

    def test_armed_waits_for_github(self) -> None:
        """With auto-merge enabled, as at 02:46Z, it waits for GitHub's merge."""
        found = [census_line(ARMED, x) for x in fc.Sight]
        line = "bats-lang/repository-prototype#1002: QUEUED -> WAIT"
        assert_that(found, equal_to([line] * len(fc.Sight)))

    def test_unarmed_merges(self) -> None:
        """With auto-merge disabled, as at 02:47:34Z, the machine merges it."""
        found = [census_line(OPEN, x) for x in fc.Sight]
        line = "bats-lang/repository-prototype#1002: MERGEABLE -> MERGE"
        assert_that(found, equal_to([line] * len(fc.Sight)))

    def test_the_command_passes(self) -> None:
        """``pitboss check-ready bats-lang/repository-prototype 1002`` exits 0."""
        call = answers(Case(pr=PR, pull=ARMED, checks=RUNS))
        printed = run(cli.main, "check-ready", PR.repo, str(PR.number), call=call)
        assert_that(printed[0], equal_to(0))

    def test_lookalike_branch_is_a_person_s(self) -> None:
        """The same body on another branch is a person's PR, which lacks sections."""
        head = first_row(PR, "pull")["head"]
        assert isinstance(head, dict)
        found = census_line(
            {**OPEN, "head": {**head, "ref": "publishing/bridge"}}, fc.Sight.WHOLE
        )
        line = "bats-lang/repository-prototype#1002: NO_SECTIONS -> PUSH"
        assert_that(found, equal_to(line))
