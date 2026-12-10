"""What ``lint pins`` is checked to do (keyword: lint-pins)."""

import typing
import unittest
from collections.abc import Callable, Mapping, Sequence

from hamcrest import assert_that, equal_to, has_item

from .pinstexts import NAME
from .pinsworld import Linted, one

Case = typing.TypeVar("Case")
Line = tuple[str, int]


def assert_clean(linted: Linted) -> None:
    """Assert a run passed and said nothing.

    Args:
        linted: the run.
    """
    assert_that((linted.status, linted.out, linted.err), equal_to((0, [], [])))


def assert_refused(linted: Linted, saying: str, at: str) -> None:
    """Assert a run was refused, naming a line for a reason.

    Args:
        linted: the run.
        saying: what the message says.
        at: ``file:line``.
    """
    tag = at + ": "
    said = [line for line in linted.err if line.startswith(tag) and saying in line]
    assert_that((linted.status, bool(said)), equal_to((1, True)), "\n".join(linted.err))


def assert_refused_each(linted: Linted, saying: str, places: Sequence[str]) -> None:
    """Assert a run was refused, naming each of several lines for a reason.

    Args:
        linted: the run.
        saying: what each message says.
        places: each ``file:line``.
    """
    for where in places:
        assert_refused(linted, saying, where)


def assert_listed(linted: Linted, at: str, reason: str) -> None:
    """Assert a run passed and listed an exception.

    Args:
        linted: the run.
        at: ``file:line``.
        reason: the exception's reason.
    """
    assert_that((linted.status, linted.err), equal_to((0, [])))
    assert_that(linted.out, has_item(f"{at}: unpinned: {reason}"))


def assert_said(linted: Linted, status: int, err: Sequence[str]) -> None:
    """Assert a run's status and all it printed on standard error.

    Args:
        linted: the run.
        status: its status.
        err: its lines on standard error.
    """
    assert_that((linted.status, linted.err), equal_to((status, list(err))))


def each(
    test: unittest.TestCase, cases: Mapping[str, Case], check: Callable[[Case], None]
) -> None:
    """Check each case as a subtest of its name.

    Args:
        test: the test.
        cases: each case by its name.
        check: what is asserted of one.
    """
    for name, given in cases.items():
        with test.subTest(name):
            check(given)


def clean(text: str) -> None:
    """Assert one file passes, saying nothing.

    Args:
        text: its text.
    """
    assert_clean(one(text))


def refused_at(saying: str) -> Callable[[Line], None]:
    """Make the check of a refused file and the line it names.

    Args:
        saying: what the message says.

    Returns:
        The check of a text and a line number.
    """
    return lambda case: assert_refused(one(case[0]), saying, f"{NAME}:{case[1]}")
