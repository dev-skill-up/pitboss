"""Check runs as the check-runs answer of a head lists them, with their suites."""

from collections.abc import Mapping


def listed(
    where: tuple[int, int], name: str, said: tuple[str, str | None], times: str
) -> Mapping[str, object]:
    """Make a check run as the check-runs answer of a head lists it.

    Args:
        where: its id, and the check suite of its workflow run.
        name: its name.
        said: its status and conclusion.
        times: when it started and, after a space, when it completed, if it did.

    Returns:
        The run.
    """
    number, suite = where
    status, conclusion = said
    started, _, completed = times.partition(" ")
    return {
        "id": number,
        "name": name,
        "status": status,
        "conclusion": conclusion,
        "check_suite": {"id": suite},
        "started_at": started,
        "completed_at": completed or None,
    }


CANCELLED = ("completed", "cancelled")
FAILED = ("completed", "failure")
PASSED = ("completed", "success")
SKIPPED = ("completed", "skipped")
RUNNING = ("in_progress", None)
