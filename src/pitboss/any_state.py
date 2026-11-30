"""Any state: of a PR, of a ticket, or what could not be parsed."""

from .kinds import Unparseable
from .states import PullState
from .ticket_states import TicketState

State = PullState | TicketState | Unparseable
