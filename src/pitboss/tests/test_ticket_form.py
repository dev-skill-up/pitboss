"""A ticket filed with a form is read back as the same form (keyword: ticket-form)."""

import json
import unittest
from collections.abc import Sequence

from hamcrest import assert_that, equal_to, instance_of

from pitboss import actions, cli, filing, hub, tickets
from pitboss import states as s
from pitboss.states import Action as Verb

from . import world
from .doubles import Spy

CLAIMS = [
    s.Claim(claim="the parser never raises", evidence="nox -s tests"),
    s.Claim(claim="a (nested) claim", evidence="grep -c `x` y | wc -l"),
]
FORMS = [
    world.ticket_form("Only a title"),
    s.TicketForm(
        title="Everything",
        priority=s.Priority.HIGHEST,
        body="Why.\n\nMore.",
        done_when=CLAIMS,
    ),
    s.TicketForm(
        title="No text", priority=s.Priority.LOW, body="", done_when=CLAIMS[:1]
    ),
    s.TicketForm(
        title="No claims", priority=s.Priority.NORMAL, body="Text", done_when=[]
    ),
]


def as_issue(w: actions.Write, **over: object) -> str:
    """The issue GitHub gives back for what was written.

    Args:
        w: the write that filed it.
        **over: fields to replace.

    Returns:
        The answer of the issues list.
    """
    issue = {
        "number": 5,
        "state": "open",
        "title": w.text,
        "body": w.body,
        "labels": [{"name": w.label}],
    }
    return json.dumps([[{**issue, **over}]])


def read_back(text: str) -> s.TicketState | s.Unparseable:
    """Read an issues answer as the parser does.

    Args:
        text: the answer.

    Returns:
        The state of its one ticket.
    """
    return tickets.ticket_states(text, "o/r", [])[0]


class TestRoundTrip(unittest.TestCase):
    """Compose, file, read."""

    def test_the_form_is_read_back_as_filed(self) -> None:
        """Every form comes back as the ticket form it was filed with."""
        for form in FORMS:
            edge = Spy()
            filing.file_ticket(form, edge)
            found = read_back(as_issue(edge.recorded[0]))
            assert_that(found, equal_to(s.TicketNeedsPr(number=5, form=form)))

    def test_the_command_line_files_the_same_form(self) -> None:
        """The arguments of ``file-ticket`` reach GitHub and come back."""
        sent: list[Sequence[str]] = []

        def gh(args: Sequence[str]) -> str:
            sent.append(args)
            return ""

        argv = ["file-ticket", "o/r", "--title", "T", "--priority", "p0", "--body", "B"]
        argv += ["--done-when", "it holds", "pytest -q"]
        assert_that(cli.main(argv, gh, gh), equal_to(0))
        fields = dict(f.split("=", 1) for f in sent[0] if "=" in f)
        write = actions.Write(
            do=Verb.FILE_TICKET,
            text=fields["title"],
            body=fields["body"],
            label=fields["labels[]"],
        )
        form = s.TicketForm(
            title="T",
            priority=s.Priority.HIGHEST,
            body="B",
            done_when=[s.Claim(claim="it holds", evidence="pytest -q")],
        )
        assert_that(
            read_back(as_issue(write)), equal_to(s.TicketNeedsPr(number=5, form=form))
        )

    def test_the_route_sends_title_body_and_label(self) -> None:
        """One POST to issues carries all three."""
        route = hub.ROUTES[Verb.FILE_TICKET]
        assert_that(
            route[2], equal_to(("title={text}", "body={body}", "labels[]={label}"))
        )


class TestUnreadable(unittest.TestCase):
    """What the parser does not take."""

    def unparseable(self, **over: object) -> s.Unparseable:  # noqa: SLD303
        """Read a filed ticket with one field replaced.

        Args:
            **over: fields to replace.

        Returns:
            The state, which must be ``Unparseable``.
        """
        edge = Spy()
        filing.file_ticket(FORMS[1], edge)
        found = read_back(as_issue(edge.recorded[0], **over))
        assert_that(found, instance_of(s.Unparseable))
        assert isinstance(found, s.Unparseable)
        return found

    def test_no_priority_label(self) -> None:
        """A ticket without a priority is not a state."""
        found = self.unparseable(labels=[{"name": "bug"}])
        assert_that(
            (found.source, found.field),
            equal_to((s.Source.ISSUE, "labels")),  # noqa: SLD801
        )  # noqa: SLD801

    def test_two_priority_labels(self) -> None:
        """A ticket with two priorities is not a state."""
        found = self.unparseable(labels=[{"name": "p0"}, {"name": "p1"}])
        assert_that(found.field, equal_to("labels"))  # noqa: SLD801

    def test_a_claim_without_evidence_has_none(self) -> None:
        """A line of the Done-when with no evidence command is a claim with none."""
        body = "Text\n\n## Done when\n\n"
        body += "* it works\n1. it holds (evidence: `x`)\n- and so\n"
        found = read_back(
            as_issue(
                actions.Write(do=Verb.FILE_TICKET, label="p1"),  # noqa: SLD801
                body=body + "\n---\n_Generated_\n",
            )
        )
        assert isinstance(found, s.TicketNeedsPr)
        claims = [(c.claim, c.evidence) for c in found.form.done_when]
        wanted = [("it works", ""), ("it holds", "x"), ("and so", "")]
        assert_that(claims, equal_to(wanted))
        assert_that(found.form.body, equal_to("Text"))

    def test_a_null_body_has_no_text_and_no_claims(self) -> None:
        """GitHub gives null for an empty body."""
        found = read_back(
            as_issue(
                actions.Write(do=Verb.FILE_TICKET, label="p2"),  # noqa: SLD801
                body=None,  # noqa: SLD801
            )  # noqa: SLD801
        )
        assert_that(
            found,
            equal_to(  # noqa: SLD801
                s.TicketNeedsPr(number=5, form=world.ticket_form("", s.Priority.NORMAL))
            ),
        )

    def test_a_closed_ticket_needs_no_form(self) -> None:
        """Only an open ticket's form is read."""
        write = actions.Write(do=Verb.FILE_TICKET)
        found = read_back(as_issue(write, state="closed", labels=[]))
        assert_that(found, equal_to(s.TicketClosed(number=5)))
