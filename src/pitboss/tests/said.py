"""Asks that say what a ruling and a plan check need (keyword: act-flags)."""

from pitboss import actions, kinds


def steps_ruling(text: str) -> actions.Ask:
    """An ask that rules the worker does the steps.

    Args:
        text: the steps.

    Returns:
        The ask.
    """
    return actions.Ask(text=text, ruling=kinds.Ruling.STEPS)


def passing(text: str) -> actions.Ask:
    """An ask that passes the Plan.

    Args:
        text: what the checker says.

    Returns:
        The ask.
    """
    return actions.Ask(text=text, verdict=kinds.Verdict.OK)
