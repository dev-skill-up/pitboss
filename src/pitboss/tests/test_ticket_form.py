"""A ticket filed with a form is read back as the same form (keyword: ticket-form)."""

import unittest

from pitboss import actions, cli, filing, hub, tickets
import pitboss.ticket_states as ticket_states
from pitboss import kinds
from pitboss import ticketed
from pitboss.kinds import Action as Verb

from . import world
from .cliworld import clocked
from .doubles import Answering, Spy, Table
from .patterns import typed, read_filed, same

CLAIMS = [
    ticketed.Claim(claim="the parser never raises", evidence="nox -s tests"),
    ticketed.Claim(claim="a (nested) claim", evidence="grep -c `x` y | wc -l"),
]
FORMS = [
    world.ticket_form("Only a title"),
    ticketed.TicketForm(
        title="Everything",
        priority=ticketed.Priority.HIGHEST,
        body="Why.\n\nMore.",
        done_when=CLAIMS,
    ),
    ticketed.TicketForm(
        title="No text", priority=ticketed.Priority.HIGH, body="", done_when=CLAIMS[:1]
    ),
    ticketed.TicketForm(
        title="No claims", priority=ticketed.Priority.NORMAL, body="Text", done_when=[]
    ),
]


class TestRoundTrip(unittest.TestCase):
    """Compose, file, read."""

    def test_the_form_is_read_back_as_filed(self) -> None:
        """Every form comes back as the ticket form it was filed with."""
        for form in FORMS:
            edge = Spy()
            filing.file_ticket(ticket_states.TicketNeedsPr(number=0, form=form), edge)
            found = world.read_back(world.as_issue(edge.recorded[0]))
            same(found, ticket_states.TicketNeedsPr(number=5, form=form))

    def test_the_command_line_files_the_same_form(self) -> None:
        """The arguments of ``file-ticket`` reach GitHub and come back."""
        gh = Answering(inner=Table())

        argv = ["file-ticket", "o/r", "--title", "T", "--priority", "p0", "--body", "B"]
        argv += ["--done-when", "it holds", "pytest -q"]
        same(cli.main(argv, gh, gh, clocked()), 0)
        fields = dict(f.split("=", 1) for f in gh.written[0] if "=" in f)
        write = actions.Write(
            do=Verb.FILE_TICKET,
            text=fields["title"],
            body=fields["body"],
            label=fields["labels[]"],
        )
        form = ticketed.TicketForm(
            title="T",
            priority=ticketed.Priority.HIGHEST,
            body="B",
            done_when=[ticketed.Claim(claim="it holds", evidence="pytest -q")],
        )
        same(
            world.read_back(world.as_issue(write)),
            ticket_states.TicketNeedsPr(number=5, form=form),
        )

    def test_the_route_sends_title_body_and_label(self) -> None:
        """One POST to issues carries all three."""
        route = hub.ROUTES[Verb.FILE_TICKET]
        same(route[2], ("title={text}", "body={body}", "labels[]={label}"))


def unparseable(**over: object) -> kinds.Unparseable:
    """Read a filed ticket with one field replaced.

    Args:
        **over: fields to replace.

    Returns:
        The state, which must be ``Unparseable``.
    """
    edge = Spy()
    filing.file_ticket(ticket_states.TicketNeedsPr(number=0, form=FORMS[1]), edge)
    found = world.read_back(world.as_issue(edge.recorded[0], **over))
    typed(found, kinds.Unparseable)
    assert isinstance(found, kinds.Unparseable)
    return found


class TestUnreadable(unittest.TestCase):
    """What the parser does not take."""

    def test_two_priority_labels(self) -> None:
        """A ticket with two priorities is not a state."""
        found = unparseable(labels=[{"name": "p0"}, {"name": "p1"}])
        same(found.field, "labels")

    def test_a_claim_without_evidence_has_none(self) -> None:
        """A line of the Done-when with no evidence command is a claim with none."""
        body = "Text\n\n## Done when\n\n"
        body += "* it works\n1. it holds (evidence: `x`)\n- and so\n"
        found = read_filed("p1", body=body + "\n---\n_Generated_\n")
        assert isinstance(found, ticket_states.TicketNeedsPr)
        claims = [(c.claim, c.evidence) for c in found.form.done_when]
        wanted = [("it works", ""), ("it holds", "x"), ("and so", "")]
        same(claims, wanted)
        same(found.form.body, "Text")

    def test_a_null_body_has_no_text_and_no_claims(self) -> None:
        """GitHub gives null for an empty body."""
        found = read_filed("p2", body=None)
        same(
            found,
            ticket_states.TicketNeedsPr(
                number=5, form=world.ticket_form("", ticketed.Priority.NORMAL)
            ),
        )

    def test_a_closed_ticket_needs_no_form(self) -> None:
        """Only an open ticket's form is read."""
        write = actions.Write(do=Verb.FILE_TICKET)
        text = world.as_issue(write, state="closed", labels=[])
        same(tickets.ticket_states(text, "o/r", []), [])
