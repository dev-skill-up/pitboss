"""The checks the rules of a branch require (pitboss#595)."""

from collections.abc import Sequence, Set

from . import kinds
from .bad import Fields
from .fields import text_of
from .reading import items, joined, object_at

RULES = kinds.Source.RULES
REQUIRED = "required_status_checks"


def required_of(rules: str) -> Set[str]:
    """Read the checks the rules of a branch require.

    Args:
        rules: the rules of the branch, every page.

    Returns:
        The context of each required check.
    """
    return {
        context
        for rule in joined(RULES, rules)
        if text_of(RULES, rule, "type") == REQUIRED
        for context in contexts_of(rule)
    }


def contexts_of(rule: Fields) -> Sequence[str]:
    """Read the checks one rule of the kind ``required_status_checks`` names.

    Args:
        rule: the rule.

    Returns:
        The context of each.
    """
    named = items(RULES, REQUIRED, object_at(RULES, rule, "parameters").get(REQUIRED))
    return [text_of(RULES, each, "context") for each in named]
