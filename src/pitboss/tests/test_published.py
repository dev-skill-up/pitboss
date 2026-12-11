"""A PR the publish workflow opened is merged on green, not given a push (pitboss#663).

bats-lang/repository-prototype#1002 (real, ``data/``) at its head
4e88415069e062712f163216eb7a7a9ae6156d9c, as GitHub answered on 2026-12-10 after it had
merged. It was opened at 01:58:33Z by the publish workflow
(``.github/workflows/publish.yml`` of repository-prototype, on the branch
``publish/<archive>`` with the body ``Published by CI from <owner>/<repo>@<sha>.``, by a
token of the user ``moshez``, so its author is no bot), auto-merge enabled at 01:58:35Z,
its three checks green, no required check on main. The test puts back what the merge
changed, with the PR open and unmerged, ``mergeable`` true and ``mergeable_state``
clean, and auto-merge as it was (enabled until 02:47:34Z, disabled after). ``pitboss
check-ready`` read it at 02:46Z as NO_SECTIONS -> PUSH (a wait since pitboss#694),
which no worker takes, so nothing merged it.
"""

import unittest
from collections.abc import Mapping, Sequence

from hamcrest import assert_that, equal_to

from pitboss import census, cli, hub, parse
from pitboss import facet_types as fc

from .cliworld import run
from .doubles import Answering, Table
from .readyworld import GREEN_RUNS, Case, table_of, with_statuses
from .real import PullAnswers, first_row, pull_field, read_answers, unmarked

PR = read_answers("bats-lang/repository-prototype", 1002)


def head_of(pr: PullAnswers) -> Mapping[str, object]:
    """Read the head of a real PR.

    Args:
        pr: the PR.

    Returns:
        Its ``head`` object.
    """
    head = first_row(pr, "pull")["head"]
    assert isinstance(head, dict)
    return head


HEAD = head_of(PR)
HEAD_REPO = HEAD["repo"]
assert isinstance(HEAD_REPO, dict)
LINE = "bats-lang/repository-prototype#1002: {}"
OPEN: Mapping[str, object] = {
    "state": "open",
    "merged": False,
    "merged_at": None,
    "merged_by": None,
    "closed_at": None,
    "mergeable": True,
    "mergeable_state": "clean",
}
ARMED: Mapping[str, object] = {
    **OPEN,
    "auto_merge": {
        "enabled_by": first_row(PR, "pull")["user"],
        "merge_method": "merge",
        "commit_title": None,
        "commit_message": None,
    },
}
# The same body on a branch the workflow does not push: a person's PR.
LOOKALIKE: Mapping[str, object] = {**OPEN, "head": {**HEAD, "ref": "publishing/x"}}
# The same body and branch from a fork, or from a fork since deleted: anyone may open
# those, so they are a person's PR.
FORK: Mapping[str, object] = {
    **OPEN,
    "head": {**HEAD, "repo": {**HEAD_REPO, "full_name": "other/repository"}},
}
DELETED_FORK: Mapping[str, object] = {**OPEN, "head": {**HEAD, "repo": None}}


def answered(pull: Mapping[str, object], pr: PullAnswers = PR) -> hub.Runner:
    """rp#1002's ``gh`` as recorded, its check runs GitHub's, its fields put back.

    Args:
        pull: the fields put back.
        pr: its answers, as recorded or with a status added.

    Returns:
        The runner.
    """
    recorded = table_of(Case(pr=pr, pull=pull))
    return Answering(
        inner=Table(answers={**recorded, "check-runs": pr.answers["check-runs"]})
    )


def lines(pull: Mapping[str, object], pr: PullAnswers = PR) -> Sequence[str]:
    """Read rp#1002 with each sight, and say it as ``census`` does.

    Args:
        pull: the fields put back.
        pr: its answers, as recorded or with a status added.

    Returns:
        Its state and the action the machine takes, for each sight.
    """
    texts = hub.fetch(answered(pull, pr), PR.repo, PR.number)
    return [
        census.line(
            PR.repo, parse.pull(texts, PR.repo, PR.number, parse.Gates(sight=x))
        )
        for x in fc.Sight
    ]


# quire#1375 (real, ``data/``, pitboss#660): plan-checked, reviewed and approved at its
# head, its base's rules keep a merge queue; read with its .md lines left out.
QUIRE = unmarked(read_answers("bats-lang/quire", 1375))
QUIRE_OPEN: Mapping[str, object] = {
    "state": "open",
    "merged": False,
    "auto_merge": None,
}
# Its checks green, ``check-ready`` among them.
QUIRE_GREEN = (*GREEN_RUNS, ("check-ready", "completed", "success"))
QUIRE_ARMED: Mapping[str, object] = {**QUIRE_OPEN, "auto_merge": ARMED["auto_merge"]}


def quire_line(pull: Mapping[str, object]) -> str:
    """Read quire#1375 with its checks green, and say it as ``census`` does.

    Args:
        pull: the fields put back.

    Returns:
        Its state and the action the machine takes.
    """
    call = Answering(
        inner=Table(answers=table_of(Case(pr=QUIRE, pull=pull, checks=QUIRE_GREEN)))
    )
    texts = hub.fetch(call, QUIRE.repo, QUIRE.number)
    return census.line(QUIRE.repo, parse.pull(texts, QUIRE.repo, QUIRE.number))


class TestPublished(unittest.TestCase):
    """The publish workflow's PR is read by its checks alone."""

    def test_recorded(self) -> None:
        """The answers are rp#1002's: its body, its branch and its head."""
        body = "Published by CI from bats-lang/bridge@" + (
            "1e490e7a06c67ea16e398d2b6a4f85b942171ebd."
        )
        found = (pull_field(PR, "body"), HEAD["ref"], HEAD["sha"])
        branch = "publish/wasm.bats-packages.dev_bridge_2026.12.10.7041"
        head = "4e88415069e062712f163216eb7a7a9ae6156d9c"
        assert_that(found, equal_to((body, branch, head)))

    def test_states(self) -> None:
        """Each shape of it is one state, said for the whole PR and without its CI."""
        stale = with_statuses(PR, ("guidelines-lint", "failure"))
        cases = {
            "armed, as at 02:46Z": (ARMED, PR, ("MERGEABLE -> MERGE",) * 2),
            "disarmed, as at 02:47:34Z": (OPEN, PR, ("MERGEABLE -> MERGE",) * 2),
            "a stale lint": (OPEN, stale, ("OUTDATED -> RERUN", "MERGEABLE -> MERGE")),
            "another branch": (LOOKALIKE, PR, ("NO_SECTIONS -> WAIT",) * 2),
            "the same from a fork": (FORK, PR, ("NO_SECTIONS -> WAIT",) * 2),
            "from a deleted fork": (DELETED_FORK, PR, ("NO_SECTIONS -> WAIT",) * 2),
        }
        for name, (pull, pr, said) in cases.items():
            with self.subTest(name):
                expected = [LINE.format(x) for x in said]
                assert_that(lines(pull, pr), equal_to(expected))

    def test_check_ready(self) -> None:
        """``pitboss check-ready bats-lang/repository-prototype 1002``, armed."""
        printed = run(
            cli.main, "check-ready", PR.repo, str(PR.number), call=answered(ARMED)
        )
        said = f"{LINE.format('MERGEABLE -> MERGE')}: PR #1002: merge it\n"
        assert_that(printed, equal_to((0, said)))

    def test_a_queue_keeps_its_wait(self) -> None:
        """quire#1375, whose base keeps a merge queue, armed and green, is queued.

        Without auto-merge it is enqueued, as before (pitboss#660).
        """
        found = [quire_line(x) for x in (QUIRE_ARMED, QUIRE_OPEN)]
        said = ["QUEUED -> WAIT", "QUEUEABLE -> ENQUEUE"]
        assert_that(found, equal_to([f"bats-lang/quire#1375: {x}" for x in said]))
