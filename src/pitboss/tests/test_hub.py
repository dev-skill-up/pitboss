"""The edge: what it asks of gh and git, with the runner injected."""

import dataclasses
import unittest
from collections.abc import Mapping, Sequence

from hamcrest import assert_that, equal_to

from pitboss import actions, hub, parse
from pitboss import states as s
from pitboss.states import Action as Verb

from . import world


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Fake:
    """A runner that answers from a table.

    Attributes:
        answers: the answer for each path it contains.
        calls: what it was asked.
    """

    answers: Mapping[str, str] = dataclasses.field(default_factory=dict)
    calls: list[Sequence[str]] = dataclasses.field(  # noqa: SLD801, SLD803
        default_factory=list
    )

    def __call__(self, args: Sequence[str]) -> str:
        """Answer one call.

        Args:
            args: the arguments of the program.

        Returns:
            The answer.
        """
        self.calls.append(args)
        return next((v for k, v in self.answers.items() if k in args[-1]), "[]")


def write(do: Verb, **kw: object) -> Sequence[Sequence[str]]:
    """Make a write and say what it asked of ``gh``.

    Args:
        do: the action.
        **kw: the fields of the write.

    Returns:
        The calls.
    """
    fake = Fake()
    github = hub.Github(_repo="o/r", _run=fake)
    github.write(actions.Write(do=do, **kw))  # type: ignore[arg-type]
    return fake.calls


MERGE = ["api", "-X", "PUT", "repos/o/r/pulls/3/merge", "-f", "merge_method=merge"]
COMMENT = ["api", "-X", "POST", "repos/o/r/issues/3/comments", "-f", "body=a\nb"]


ANSWERS = {
    "comments": world.comments("x"),
    "check-runs": world.checks(),
    "issues/7": '[{"body": "t"}]',
    "pulls/3": world.pull(),
}


class TestHub(unittest.TestCase):
    """Hub."""

    def test_merge(self) -> None:
        """Merge."""
        assert_that(write(Verb.MERGE, number=3), equal_to([MERGE]))

    def test_comment_forms(self) -> None:
        """Comment forms."""
        for do in (Verb.REVIEW, Verb.PLAN_CHECK, Verb.RULING):
            assert_that(write(do, number=3, text="a\nb"), equal_to([COMMENT]))

    def test_update_branch(self) -> None:
        """Update branch."""
        assert_that(
            write(Verb.UPDATE_BRANCH, number=3),
            equal_to([["api", "-X", "PUT", "repos/o/r/pulls/3/update-branch"]]),
        )

    def test_pr_create(self) -> None:
        """Pr create."""
        call = write(Verb.PR_CREATE, text="T", branch="work")[0]
        assert_that(
            list(call[4:]),
            equal_to(
                [
                    "-f",
                    "head=work",
                    "-f",
                    "base=main",
                    "-f",
                    "title=T",
                    "-f",
                    "draft=true",
                ]
            ),
        )

    def test_file_ticket(self) -> None:
        """File ticket."""
        assert_that(write(Verb.FILE_TICKET, text="T")[0][-1], equal_to("title=T"))

    def test_dispatch(self) -> None:
        """Dispatch."""
        call = write(Verb.DISPATCH, branch="br")[0]
        assert_that(
            call[3], equal_to("repos/o/r/actions/workflows/check.yml/dispatches")
        )
        assert_that(call[-1], equal_to("ref=br"))

    def test_undraft(self) -> None:
        """Undraft."""
        call = write(Verb.UNDRAFT, number=3)[0]
        assert_that(
            call,
            equal_to(["api", "-X", "POST", "repos/o/r/pulls/3/ccr/ready_for_review"]),
        )

    def test_every_write_is_rest(self) -> None:
        """No action asks ``gh`` for graphql, and each is a call under the repo."""
        gh = {do for do in Verb if do not in {Verb.PUSH, Verb.REPORT}}
        assert_that(set(hub.ROUTES), equal_to(gh))
        for do in gh:
            call = write(do, number=3, text="t", branch="b")[0]
            assert_that("graphql" in call, equal_to(False))
            assert_that(call[:2], equal_to(["api", "-X"]))
            assert_that(call[3].startswith("repos/o/r/"), equal_to(True))

    def test_fetch(self) -> None:
        """Fetch."""
        fake = Fake(answers={"pulls/3/files": world.files("a"), **ANSWERS})
        texts = hub.fetch(fake, "o/r", 3)
        assert_that(texts.files, equal_to(world.files("a")))
        assert_that(
            texts.tickets, equal_to([(s.Ref(repo="o/r", number=7), '[{"body": "t"}]')])
        )
        assert_that(
            all(c[:3] == ["api", "--paginate", "--slurp"] for c in fake.calls),
            equal_to(True),
        )
        paths = [c[-1] for c in fake.calls]
        assert_that(
            f"repos/o/r/commits/{world.HEAD}/check-runs" in paths, equal_to(True)
        )

    def test_fetch_of_unreadable_pull_asks_no_checks(self) -> None:
        """Fetch of unreadable pull asks no checks."""
        texts = hub.fetch(Fake(answers={"pulls/3": "[]"}), "o/r", 3)
        assert_that(texts.checks, equal_to("[]"))
        found = parse.pull(texts, "o/r", 3)
        assert_that(isinstance(found, s.Unparseable), equal_to(True))

    def test_call_program(self) -> None:
        """Call program."""
        assert_that(hub.call_program("echo", ["hi"]), equal_to("hi\n"))
        assert_that(hub.call_gh(["--version"]).startswith("gh"), equal_to(True))
        assert_that("git version" in hub.call_git(["--version"]), equal_to(True))

    def test_queue_joins_the_queue(self) -> None:
        """A queue merge is ``gh pr merge``, not the PUT."""
        calls = write(Verb.MERGE, number=3, how=s.Merge.QUEUE)
        assert_that(calls, equal_to([["pr", "merge", "3", "--repo", "o/r", "--merge"]]))

    def test_fetch_reads_the_rules_of_the_base(self) -> None:
        """The edge asks for the rules of the PR's base branch."""
        fake = Fake(answers={"pulls/3": world.pull()})
        hub.fetch(fake, "o/r", 3)
        assert_that(
            ["api", "--paginate", "--slurp", "repos/o/r/rules/branches/main"]
            in [list(c) for c in fake.calls],
            equal_to(True),
        )
