"""The brief of a ticket that is not opened a PR for yet, or waits."""

from . import handles, markup, ticket_states


def brief_stopped(
    state: (
        ticket_states.TicketNeedsPr
        | ticket_states.TicketPressed
        | ticket_states.TicketHasPr
        | ticket_states.TicketConditional
        | ticket_states.TicketSplit
        | ticket_states.TicketPiece
        | ticket_states.TicketBlocked
    ),
) -> str:
    """Say what a ticket that is not opened a PR for yet waits for.

    Args:
        state: the state.

    Returns:
        One line.
    """
    match state:
        case ticket_states.TicketNeedsPr(number=number, form=form):
            return f"ticket #{number}: open a PR for {form.title}; {markup.RULE}"
        case ticket_states.TicketPressed():
            return brief_pressed(state)
        case ticket_states.TicketHasPr(number=number, pull=pull):
            return f"ticket #{number}: wait for PR #{pull}"
        case ticket_states.TicketConditional():
            return brief_condition(state)
        case ticket_states.TicketSplit():
            return brief_split(state)
        case ticket_states.TicketPiece():
            return brief_piece(state)
        case _:
            return brief_blocked(state)


def brief_reopened(state: ticket_states.TicketReopened) -> str:
    """Say a ticket open again after a merged PR that fixes it (pitboss#634).

    Args:
        state: the state.

    Returns:
        One line.
    """
    return (
        f"ticket #{state.number}: reopened after {handles.waits_of(state.pulls)} "
        "merged; a ticket is never reopened, so only the owner closes it or files "
        "what is left as a new ticket"
    )


def brief_split(state: ticket_states.TicketSplit) -> str:
    """Say a ticket that is a step an open item lists.

    Args:
        state: the state.

    Returns:
        One line, which begins with the number and says ``SPLIT``.
    """
    return (
        f"ticket #{state.number}: SPLIT: stage {state.stage} of the plan on "
        f"{state.parent.repo}#{state.parent.number}; file a ticket for each of its "
        f"{len(state.steps)} stages and close the parent, Broken into them"
    )


def brief_piece(state: ticket_states.TicketPiece) -> str:
    """Say a ticket that is a piece of open items that do not list it.

    Args:
        state: the state.

    Returns:
        One line, which begins with the number and says ``SPLIT``.
    """
    return (
        f"ticket #{state.number}: SPLIT: a piece of "
        f"{handles.waits_of(state.parents)}; "
        "fold it into the parent, do not work it"
    )


def brief_pressed(state: ticket_states.TicketPressed) -> str:
    """Say a ticket to start while the runners are under pressure.

    Args:
        state: the state.

    Returns:
        One line.
    """
    return (
        f"ticket #{state.number}: start a worker on {state.form.title}; its push, "
        "PR, merge and re-run are held by runner pressure, local work goes on"
    )


def brief_condition(state: ticket_states.TicketConditional) -> str:
    """Say the words a ticket waits for, which name no item.

    Args:
        state: the state.

    Returns:
        One line.
    """
    return (
        f"ticket #{state.number}: wait until {'; '.join(state.conditions)}; "
        "no item names it, so only the owner can say it is met"
    )


def brief_blocked(state: ticket_states.TicketBlocked) -> str:
    """Say the items a ticket waits for.

    Args:
        state: the state.

    Returns:
        One line.
    """
    return (
        f"ticket #{state.number}: cannot be worked on until "
        f"{handles.waits_of(state.refs)}"
    )
