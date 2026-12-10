"""The state of a PR whose failures were before a change they read (pitboss#662).

A stale failure is not one to fix: a comment or a job's own re-run runs it again.
The parser reads it after the plan check and an approving review, which read no
CI, so neither CI's lateness nor runner pressure, which holds the re-run, holds
that work, and ``check-ready`` (which reads a PR ``WITHOUT_CI``) and ``act`` name
the same state.
"""

from .lights import Light, named
from .seen import Seen
from .states import Outdated


def stale(r: Seen) -> Outdated:
    """Name the state of failures that were before a change they read.

    Args:
        r: what was read of the PR.

    Returns:
        ``Outdated``.
    """
    return Outdated(
        pr=r.pr, checks=named(r.lights, Light.OUTDATED), jobs=r.flags.reds.jobs
    )
