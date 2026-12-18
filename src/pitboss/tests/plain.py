"""A reporter for ``virtue`` that writes no colour codes (keyword: plain-report).

A PR body's evidence is what a command printed, in a fence: the default reporter's
colour codes would be bytes a reader cannot see. ``--reporter
pitboss.tests.plain.reporter`` writes the same report without them.
"""

import importlib


def reporter() -> object:
    """Make virtue's default reporter, its outputter without colour.

    virtue has no type information, so it is reached by name.

    Returns:
        The reporter.
    """
    made = importlib.import_module("virtue.reporters")
    plain: object = made.ComponentizedReporter(outputter=made.Outputter(colored=False))
    return plain
