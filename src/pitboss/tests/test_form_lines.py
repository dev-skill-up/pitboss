"""A comment is a form only when its first lines are the lines pitboss writes.

A trusted comment that starts with a form's words and is not the form is an
ordinary comment: the state is the one without it (pitboss#625, folded into
pitboss#597). A ``Fixes owner/repo#N`` line names a ticket of that repository.
"""

import unittest

from pitboss import cli, handles, pulls, thread
from pitboss.bad import Bad
from pitboss.kinds import Tag

from . import shapes, world
from .cliworld import fake, one_issue, run_next
from .patterns import same

# A ruling that gives steps, as the old tooling wrote it: the state they leave.
STEPS = f"Opus ruling at head {world.HEAD}.\nSteps: 1. do it"
# For each form, a free-form comment that starts with its words (pitboss#625).
FREE_FORM = {
    "Independent review": "Independent review of the Plan: it reads well.",
    "Verdict:": "Verdict: the Plan is fine, the Execution is not done.",
    "Opus ruling": "Opus ruling pending; the owner reads it tonight.",
    "Ruling steps done": "Ruling steps done, except the second one.",
    "## Adversarial review": (
        "## Adversarial review\n\nNothing found yet.\n\nVerdict: approved"
    ),
}


# Comments the parser once refused for the whole repository: a first line that
# names a head but no grade, one that names nothing, an "Opus ruling" line alone.
ONCE_REFUSED = [
    f"Independent review (x) of head {world.HEAD}: perhaps",
    "Independent review of nothing",
    "Opus ruling",
]


class TestFreeForm(unittest.TestCase):
    """A comment that starts with a form's words is ordinary."""

    def test_each_form_key(self) -> None:
        """After a ruling's steps, each free-form comment leaves them RULING_STEPS."""
        for key, text in FREE_FORM.items():
            with self.subTest(key):
                shapes.sweep_kinds(
                    self, [(Tag.RULING_STEPS, {"thread": [STEPS, text]}, {})]
                )

    def test_once_refused(self) -> None:
        """A comment that is no form's first lines is ordinary, not unparseable."""
        for text in ONCE_REFUSED:
            with self.subTest(text):
                shapes.sweep_kinds(
                    self, [(Tag.RULING_STEPS, {"thread": [STEPS, text]}, {})]
                )

    def test_a_review_read_from_no_review_line(self) -> None:
        """``read_review`` of a comment that is no review names its first line."""
        with self.assertRaises(Bad) as raised:
            thread.read_review("hello\nthere")
        same(raised.exception.args[1:], ("head", "hello"))

    def test_each_form_as_written(self) -> None:
        """Each form as pitboss writes it is still read."""
        old = "Opus ruling\nRuling: escalate to the owner"
        gate = f"## Adversarial review\n\nReviewed: {world.HEAD}\n\nVerdict: approved"
        shapes.sweep_kinds(
            self,
            [
                (Tag.MERGEABLE, {"thread": shapes.plan_then()}, {}),
                (Tag.RULING_STEPS, {"thread": [STEPS]}, {}),
                (Tag.RULING_OWNER, {"thread": [old]}, {}),
                (Tag.MERGEABLE, {"thread": [*shapes.plan_then(), gate]}, {}),
            ],
        )


class TestFixesElsewhere(unittest.TestCase):
    """``Fixes owner/repo#N`` (pitboss#597's first row)."""

    def test_next_reads_the_ticket_of_the_repository_named(self) -> None:
        """``next`` asks the ticket of ``o/tickets``, never ``o/r``'s of that number."""
        body = "## Plan\nDo it\n## Execution\nDone\nFixes o/tickets#5\n"
        call = fake(
            runs={
                "pulls/3": world.pull(body=body),
                "tickets/issues/5": one_issue(5, "T", "x"),
            }
        )
        _, out = run_next(cli.main, call)
        asked = [c[-1] for c in call.calls]
        same(out.splitlines()[0], "none o/r MERGE: PR #3: merge it")
        same("repos/o/tickets/issues/5" in asked, True)
        same([a for a in asked if a.startswith("repos/o/r/issues/5")], [])

    def test_a_fixes_line_in_code_is_quoted(self) -> None:
        """``Fixes`` in a code span or a block names no ticket (pitboss#649's body)."""
        body = (
            "Fixes #7\n\n`next` on a PR with `Fixes o/tickets#5` asks it.\n\n"
            "```\nFixes o/x#6\n```\n"
        )
        same(pulls.refs(body, "o/r"), [handles.Ref(repo="o/r", number=7)])
