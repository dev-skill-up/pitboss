"""How a base branch takes a PR."""

import enum


class Merge(enum.Enum):
    """How the base branch takes a PR.

    Attributes:
        DIRECT: the PR is merged by one call.
        QUEUE: the branch requires a merge queue, and the PR joins it.
    """

    DIRECT = enum.auto()
    QUEUE = enum.auto()
