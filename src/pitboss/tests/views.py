"""The two states one parse gives (keyword: one-parse).

``act`` and ``check-ready`` print the one state ``parse.read`` gives first; the
exit of ``check-ready`` is keyed on the second, the same dossier with the facets
that are not the PR's own set aside (``verdicts.py``). ``readyworld.viewed`` reads
one of them.
"""

import enum


class View(enum.Enum):
    """Which state of the one parse is looked at.

    Attributes:
        ACT: the state ``act`` and ``check-ready`` print.
        VERDICT: the state ``check-ready``'s exit is keyed on.
    """

    ACT = 0
    VERDICT = 1
