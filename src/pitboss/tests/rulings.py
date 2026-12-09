"""What the machine's rule for a state is: a wait, the owner's or nothing pending."""

from hamcrest import assert_that, equal_to, instance_of

from pitboss import machine
import pitboss.kinds as kinds
from pitboss.kinds import Tagged


def waits_on(found: Tagged, on: kinds.Awaited) -> None:
    """Assert that the machine's rule for a state is a wait on an event.

    Args:
        found: the state.
        on: the event.
    """
    rule = machine.next_rule(found).do
    assert_that(rule, instance_of(kinds.Wait))
    assert_that(getattr(rule, "on", None), equal_to(on))


def owned(found: Tagged) -> None:
    """Assert that the machine's rule for a state is the owner's.

    Args:
        found: the state.
    """
    assert_that(machine.next_rule(found).do, instance_of(kinds.Owner))


def settled(found: Tagged) -> None:
    """Assert that the machine's rule for a state is nothing pending.

    Args:
        found: the state.
    """
    assert_that(machine.next_rule(found).do, instance_of(kinds.Settled))
