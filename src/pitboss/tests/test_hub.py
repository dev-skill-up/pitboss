"""The edge: what it asks of gh and git, with the runner injected."""

import unittest
from collections.abc import Mapping, Sequence

from hamcrest import assert_that, equal_to

from pitboss import actions, hub, parse
from pitboss import states as s
from pitboss.states import Action as Verb

from . import world


class Fake:
    """Fake."""

    def __init__(self, answers: Mapping[str, str] | None = None) -> None:
        """init  ."""
        self.calls: list[Sequence[str]] = []
        self.answers = answers or {}

    def __call__(self, args: Sequence[str]) -> str:
        """call  ."""
        self.calls.append(args)
        return next((v for k, v in self.answers.items() if k in args[-1]), "[]")


def write(do: Verb, **kw: object) -> Sequence[Sequence[str]]:
    """Write."""
    fake = Fake()
    hub.Github(_repo="o/r", _run=fake).write(actions.Write(do=do, **kw))  # type: ignore[arg-type]
    return fake.calls


class TestHub(unittest.TestCase):
    """Hub."""

    def test_merge(self) -> None:
        """Merge."""
        assert_that(
            write(Verb.MERGE, number=3),
            equal_to(
                [
                    [
                        "api",
                        "-X",
                        "PUT",
                        "repos/o/r/pulls/3/merge",
                        "-f",
                        "merge_method=merge",
                    ]
                ]
            ),
        )

    def test_comment_forms(self) -> None:
        """Comment forms."""
        for do in (Verb.REVIEW, Verb.PLAN_CHECK, Verb.RULING):
            assert_that(
                write(do, number=3, text="a\nb"),
                equal_to(
                    [
                        [
                            "api",
                            "-X",
                            "POST",
                            "repos/o/r/issues/3/comments",
                            "-f",
                            "body=a\nb",
                        ]
                    ]
                ),
            )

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
        call = write(Verb.UNDRAFT, number=3, node="NODE")[0]
        assert_that(call[:3], equal_to(["api", "graphql", "-f"]))
        assert_that(call[3], equal_to("id=NODE"))

    def test_push_is_not_forced(self) -> None:
        """Push is not forced."""
        fake = Fake()
        hub.Git(_run=fake).write(actions.Write(do=Verb.PUSH, branch="br"))
        assert_that(fake.calls, equal_to([["push", "origin", "HEAD:br"]]))

    def test_fetch(self) -> None:
        """Fetch."""
        fake = Fake(
            {
                "pulls/3/files": world.files("a"),
                "comments": world.comments("x"),
                "check-runs": world.checks(),
                "issues/7": '[{"body": "t"}]',
                "pulls/3": world.pull(),
            }
        )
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
        texts = hub.fetch(Fake({"pulls/3": "[]"}), "o/r", 3)
        assert_that(texts.checks, equal_to("[]"))
        found = parse.pull(texts, "o/r", 3)
        assert_that(isinstance(found, s.Unparseable), equal_to(True))

    def test_call_program(self) -> None:
        """Call program."""
        assert_that(hub.call_program("echo", ["hi"]), equal_to("hi\n"))
        assert_that(hub.call_gh(["--version"]).startswith("gh"), equal_to(True))
        assert_that("git version" in hub.call_git(["--version"]), equal_to(True))
