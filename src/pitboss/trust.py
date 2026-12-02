"""Who is trusted to comment a form on a PR (keyword: trust, pitboss#592).

A comment counts when its ``author_association`` is OWNER, MEMBER or
COLLABORATOR, or when its author has write access to the repository. The
check-ready job's log showed moshez, a member whose organization membership is
private, as CONTRIBUTOR to the job's ``GITHUB_TOKEN`` (MEMBER to a user's token),
so for each author the association does not trust, the edge asks the author's
permission on the repository: ``GET /repos/{owner}/{repo}/collaborators/{username}
/permission``, which GitHub documents for installation tokens with the
``metadata`` read permission that every ``GITHUB_TOKEN`` has. Its ``permission``
is a legacy base role, ``admin``, ``write``, ``read`` or ``none`` (maintain reads
as write, triage as read); admin and write are trusted. A read-only member with
private membership is trusted by a user's token and not by the job's.
"""

import dataclasses
from collections.abc import Mapping, Sequence, Set

from .fields import one_of, text_of
from .kinds import Source
from .reading import one

WRITERS = {"admin", "write"}


PERMISSIONS = WRITERS | {"read", "none"}


Permissions = Sequence[tuple[str, str]]


@dataclasses.dataclass(frozen=True, slots=True, kw_only=True)
class Commented:
    """The comments of a PR and the access of the authors the edge asked about.

    Attributes:
        comments: the comments answer.
        permissions: each login the association does not trust, and the answer of
            its permission on the repository.
    """

    comments: str
    permissions: Permissions = ()


def permission_of(text: str) -> str:
    """Read an author's permission on the repository.

    Args:
        text: the answer of ``collaborators/{username}/permission``.

    Returns:
        ``admin``, ``write``, ``read`` or ``none``.
    """
    answer = one(Source.PERMISSIONS, text)
    return one_of(
        Source.PERMISSIONS,
        "permission",
        text_of(Source.PERMISSIONS, answer, "permission"),
        PERMISSIONS,
    )


def access_of(permissions: Permissions) -> Mapping[str, str]:
    """Read the permission of each author asked about.

    Args:
        permissions: each login and the answer for it.

    Returns:
        Each login's permission.
    """
    return {login: permission_of(text) for login, text in permissions}


def vouched(permissions: Permissions) -> Set[str]:
    """Name the authors with write access.

    Args:
        permissions: each login and the answer for it.

    Returns:
        Their logins.
    """
    return {k for k, v in access_of(permissions).items() if v in WRITERS}
