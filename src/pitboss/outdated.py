"""The state of a PR whose failures were before a change they read (pitboss#662).

A stale failure is not one to fix: a comment or a job's own re-run runs it again.
The parser reads it after the plan check and an approving review, which read no
CI, so neither CI's lateness nor runner pressure, which holds the re-run, holds
that work, and ``check-ready`` and ``act`` name the same state (they read one
parse, keyword: one-parse).
"""

from .lights import Light, named
from .seen import Seen
from .kinds import Tag
from .states import ChecksPending, Outdated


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


def refused_body(r: Seen) -> ChecksPending:
    """Name the state of a PR whose body the lint refused (pitboss#681).

    A push does not fix a body: the PR waits for the lint to run again on the
    edited body, and ``check-ready`` and ``act`` both read it so.

    Args:
        r: what was read of the PR.

    Returns:
        ``ChecksPending``, tagged ``BODY_REFUSED``, with the lints that refused.
    """
    return ChecksPending(
        pr=r.pr, pending=named(r.lights, Light.BODY_REFUSED), tag=Tag.BODY_REFUSED
    )
