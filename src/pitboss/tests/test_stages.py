"""A parent that lists its steps is broken along them, once (pitboss#611).

A ticket that says it is stage N of an open parent whose text lists a stage N is
``TicketSplit``: one ticket is filed for each listed stage and the parent is closed,
Broken into them. A piece the parent does not list is ``TicketPiece``, refused.
"""

import contextlib
import io
import json
import unittest
from collections.abc import Mapping, Sequence

from hamcrest import assert_that, contains_string, equal_to

from pitboss import briefs, cli, machine, splitting, tickets
from pitboss import ticket_states as ts
from pitboss.handles import Known, Ref
from pitboss.kinds import Action as Verb, Tag
from pitboss.ticketed import Priority

from . import world
from .cliworld import clocked
from .doubles import Answering, Table, Writing
from .patterns import has, same, typed
from .rulings import owned

REPO = "o/r"
ONE = Ref(repo=REPO, number=1)
TABLE = """## Design

Some design.

### 4. Staged plan

| Stage | Content | Risk |
|---|---|---|
| 1 | the `look` enum | low |
| **2** | the `look` type and its total choice | medium |
| Stage 3 | the callers | high |

### 5. Risks

| 9 | not a stage | none |
"""
LIST = """Plan.

## Steps

1. first the enum
2) then the type
"""
Read = ts.TicketNeedsPr | ts.TicketSplit | ts.TicketPiece
PIECE = ts.TicketPiece(number=0, parents=[ONE])
STAGES = [
    ts.Stage(number=1, text="the `look` enum"),
    ts.Stage(number=2, text="the `look` type and its total choice"),
    ts.Stage(number=3, text="the callers"),
]


def parent(labels: Sequence[str] = ("p1",), state: str = "open") -> str:
    """Make the answer for the parent, ticket 1.

    Args:
        labels: its labels.
        state: its state.

    Returns:
        The answer.
    """
    row = {
        "number": 1,
        "state": state,
        "title": "umbrella",
        "body": "The umbrella.",
        "labels": [{"name": x} for x in labels],
    }
    return json.dumps([row])


def comments(text: str) -> str:
    """Make the comments answer of the parent, the plan in one.

    Args:
        text: the plan.

    Returns:
        The answer.
    """
    return json.dumps([[{"body": "first"}, {"body": text}]])


def under(body: str, known: Known) -> Read:
    """Read a ticket that is not filed yet, by the parents that are read.

    Args:
        body: its text.
        known: what was read of its parents.

    Returns:
        The state.
    """
    form = world.form("Stage two", body=body)
    return splitting.new_ticket(form, REPO, known)


def new(body: str, state: str = "open", plan: str = TABLE) -> Read:
    """Read a ticket that is not filed yet, by a parent with a plan.

    Args:
        body: its text.
        state: the state of the parent.
        plan: the text of the parent's comments.

    Returns:
        The state.
    """
    return under(body, Known(answers={ONE: parent(state=state)}, plans={ONE: plan}))


def run(argv: Sequence[str], answers: Mapping[str, str]) -> tuple[int, str, Writing]:
    """Run a command against faked ``gh`` answers.

    Args:
        argv: the command line.
        answers: what ``gh`` answers, by the path asked for.

    Returns:
        The exit status, what it printed and the ``gh`` it ran.
    """
    gh = Answering(inner=Table(answers=answers))
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = cli.main(list(argv), gh, gh, clocked())
    return code, out.getvalue(), gh


def filed(
    body: str, *flags: str, plan: str = TABLE, labels: Sequence[str] = ("p1",)
) -> tuple[int, str, Sequence[Sequence[str]]]:
    """Run ``file-ticket`` against a parent that has a plan in a comment.

    Args:
        body: the text of the ticket.
        *flags: more of the command line.
        plan: the plan.
        labels: the labels of the parent.

    Returns:
        The exit status, what it printed and the writes made.
    """
    answers = {"issues/1/comments": comments(plan), "issues/1": parent(labels)}
    argv = ["file-ticket", REPO, "--title", "t", "--priority", "p2", "--body", body]
    code, out, gh = run([*argv, *flags], answers)
    return code, out, gh.written


def stage_two() -> str:
    """Make the answer for ticket 5, which says it is stage 2 of the parent.

    Returns:
        The answer.
    """
    row = {
        "number": 5,
        "state": "open",
        "title": "Stage two",
        "body": "Stage 2 of the plan on o/r#1",
        "labels": [{"name": "p2"}],
    }
    return json.dumps([row])


class TestListed(unittest.TestCase):
    """What a text lists as its steps."""

    def test_a_table_under_a_heading_that_says_stages(self) -> None:
        """Its rows, up to the next heading; a header row is no stage."""
        same(list(splitting.listed(TABLE)), STAGES)

    def test_a_numbered_list_under_a_heading_that_says_steps(self) -> None:
        """Both markers of a list."""
        same(
            list(splitting.listed(LIST)),
            [
                ts.Stage(number=1, text="first the enum"),
                ts.Stage(number=2, text="then the type"),
            ],
        )

    def test_a_text_with_no_such_heading_lists_none(self) -> None:
        """A table of anything else is no plan."""
        same(list(splitting.listed("## Risks\n\n| 1 | a | b |\n")), [])

    def test_a_ticket_whose_body_cannot_be_read_is_a_step_of_nothing(self) -> None:
        """A body that is no text names no parent."""
        same(list(tickets.staged_of({"body": 3}, REPO)), [])

    def test_a_heading_that_is_the_last_line(self) -> None:
        """The section is the rest of the text."""
        same(
            list(splitting.listed("### Stages\n1. one")),
            [ts.Stage(number=1, text="one")],
        )


class TestRead(unittest.TestCase):
    """What a ticket that says it is a step reads as."""

    def test_a_step_the_parent_lists(self) -> None:
        """The stage, the parent, every stage and the parent's priority."""
        found = new("Stage 2 of the plan on o/r#1.")
        same(
            found,
            ts.TicketSplit(
                number=0,
                form=world.form("Stage two", body="Stage 2 of the plan on o/r#1."),
                parent=ONE,
                stage=2,
                steps=STAGES,
                priority=Priority.HIGH,
            ),
        )

    def test_step_and_stage_read_the_same(self) -> None:
        """A body that begins "Step 1 of" is a split as "Stage 1 of" is."""
        for word in ("Stage", "Step"):
            with self.subTest(word):
                found = new(f"{word} 2 of o/r#1.")
                assert isinstance(found, ts.TicketSplit)
                same(found.parent, ONE)
                same(found.stage, 2)
        same(
            list(splitting.parents("Step 1 of o/r#1.", REPO)),
            list(splitting.parents("Stage 1 of o/r#1.", REPO)),
        )
        same(
            list(splitting.stages_of("Step 1 of o/r#1.", REPO)),
            list(splitting.stages_of("Stage 1 of o/r#1.", REPO)),
        )

    def test_the_words_of_a_piece_and_of_a_step_are_one_set(self) -> None:
        """What opens a piece is what opens a stage, for every word."""
        each_opener = ("piece", "step", "part", "stage")
        for lead in each_opener:
            for number in ("", " 3"):
                text = f"{lead}{number} of o/r#1"
                with self.subTest(text):
                    same(
                        bool(splitting.parents(text, REPO)),
                        bool(splitting.PIECE.search(text)),
                    )
                    same(
                        [n for n, _ in splitting.stages_of(text, REPO)],
                        [int(number)] if number else [],
                    )

    def test_a_parent_with_no_label_gives_its_own_priority(self) -> None:
        """The ticket's priority stands."""
        known = Known(answers={ONE: parent(labels=())}, plans={ONE: TABLE})
        found = under("Stage 2 of o/r#1", known)
        assert isinstance(found, ts.TicketSplit)
        same(found.priority, found.form.priority)

    def test_a_step_the_parent_does_not_list_is_a_piece(self) -> None:
        """Stage 9 is in no plan; so is a part with no number."""
        for body in ("Stage 9 of o/r#1", "Part of o/r#1"):
            with self.subTest(body):
                same(new(body), PIECE)

    def test_a_parent_with_no_plan_makes_a_piece(self) -> None:
        """Nothing is listed."""
        same(new("Stage 2 of o/r#1", plan=""), PIECE)

    def test_a_parent_in_another_repository_makes_a_piece(self) -> None:
        """A parent is broken only from its own repository."""
        other = Ref(repo="x/y", number=1)
        known = Known(answers={other: parent()}, plans={other: TABLE})
        found = under("Stage 2 of x/y#1", known)
        same(found, ts.TicketPiece(number=0, parents=[other]))

    def test_a_closed_parent_is_not_one(self) -> None:
        """Nothing is left to break."""
        typed(new("Stage 2 of o/r#1", state="closed"), Tag.TICKET_NEEDS_PR)

    def test_the_comments_of_the_parent_are_joined(self) -> None:
        """Bodies one after the other; an unreadable answer says nothing."""
        same(splitting.comments_text(comments("b")), "first\n\nb")
        same(splitting.comments_text("not json"), "")

    def test_the_machine_acts_on_a_step_and_leaves_a_piece(self) -> None:
        """The step has an action; the piece is the owner's."""
        step = new("Stage 2 of o/r#1")
        assert_that(machine.next_rule(step).do, equal_to(Verb.SPLIT))
        owned(new("Stage 9 of o/r#1"))

    def test_the_brief_says_to_break_the_parent(self) -> None:
        """It names the stage, the parent and the number of stages."""
        briefed = briefs.brief(new("Stage 2 of o/r#1"))
        has(briefed, "SPLIT: stage 2 of the plan on o/r#1; file a ticket for each")
        has(briefed, "3 stages and close the parent, Broken into them")


class TestFiling(unittest.TestCase):
    """The filing of a step, and of a piece."""

    def test_a_step_files_every_stage_and_closes_the_parent(self) -> None:
        """A ticket for each stage, the comment on the parent, and its closing."""
        code, out, written = filed("Stage 2 of the plan on o/r#1.")
        same(code, 0)
        has(out, "Done(do=<Action.SPLIT")
        same(
            [c[3] for c in written],
            ["repos/o/r/issues"] * 3
            + ["repos/o/r/issues/1/comments"]
            + ["repos/o/r/issues/1"],
        )
        same(written[4][2], "PATCH")
        same(written[4][-1], "state=closed")

    def test_its_own_ticket_keeps_its_title_and_the_others_take_the_plans(self) -> None:
        """The titles and the labels of the three tickets filed."""
        _, _, written = filed("Stage 2 of the plan on o/r#1.")
        same(
            [c[5] for c in written[:3]],
            [
                "title=Stage 1 of the plan on o/r#1",
                "title=t",
                "title=Stage 3 of the plan on o/r#1",
            ],
        )
        same(
            [c[-1] for c in written[:3]], ["labels[]=p1", "labels[]=p2", "labels[]=p1"]
        )

    def test_the_parent_is_told_what_it_was_broken_into(self) -> None:
        """The comment lists each stage."""
        _, _, written = filed("Stage 2 of the plan on o/r#1.")
        has(written[3][-1], "Broken into a ticket for each stage of its plan")
        has(written[3][-1], "- stage 2: the `look` type and its total choice")

    def test_a_dry_run_writes_nothing(self) -> None:
        """The dry run says it would."""
        code, out, written = filed("Stage 2 of o/r#1", "--dry-run")
        same((code, written), (0, []))
        has(out, "Done(do=<Action.SPLIT")

    def test_a_piece_the_parent_does_not_list_files_nothing(self) -> None:
        """Exit non-zero, SPLIT and the parent, nothing written."""
        code, out, written = filed("Stage 9 of o/r#1")
        same((code, written), (1, []))
        has(out, "SPLIT: a piece of o/r#1")

    def test_a_ticket_already_filed_is_not_filed_again(self) -> None:
        """Ticket 5 is stage 2: the others are filed, and the parent is closed."""
        answers = {
            "issues/1/comments": comments(TABLE),
            "issues/1": parent(),
            "issues/5": stage_two(),
        }
        code, _, gh = run(["act-ticket", REPO, "5"], answers)
        same(code, 0)
        same(
            [c[5] for c in gh.written[:2]],
            [
                "title=Stage 1 of the plan on o/r#1",
                "title=Stage 3 of the plan on o/r#1",
            ],
        )
        same(len(gh.written), 4)

    def test_a_list_of_tickets_reads_the_plans_it_names(self) -> None:
        """The comments of the parent are read for the ticket that says it is a step."""
        answers = {
            "issues?state=open": json.dumps([json.loads(stage_two())]),
            "issues/1/comments": comments(TABLE),
            "issues/1": parent(),
        }
        _, out, _ = run(["next", "--repo", REPO], answers)
        has(out, "SPLIT: stage 2 of the plan on o/r#1")


class TestPiece(unittest.TestCase):
    """A piece is the owner's, and says so."""

    def test_the_action_is_said_on_the_ticket(self) -> None:
        """The comment names the parent and cites the rule."""
        piece = ts.TicketPiece(number=5, parents=[ONE])
        assert_that(machine.ruling_of(piece), contains_string("rules.md#L190-L195"))
        owned(piece)
