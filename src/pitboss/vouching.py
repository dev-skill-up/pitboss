"""The authors whose access the edge asks, and the log of each comment's trust.

``trust.py`` says why the access is asked (keyword: trust, pitboss#592).
"""

from collections.abc import Mapping, Sequence, Set

from .bad import Bad, Fields
from .kinds import Source
from .reading import joined
from .thread import TRUSTED, association_of, login_of, trusted
from .trust import WRITERS, Permissions, access_of


def unvouched(comments: str) -> Sequence[str]:
    """Name the authors whose association does not trust them, to ask their access.

    Args:
        comments: the comments answer.

    Returns:
        Each such login once, in the order they first comment; none when the
        answer cannot be read (the parser then says why).
    """
    try:
        found = [
            login_of(c)
            for c in joined(Source.COMMENTS, comments)
            if association_of(c) not in TRUSTED
        ]
    except Bad:
        return []
    return list(dict.fromkeys(found))


def logged(each: Fields, access: Mapping[str, str], writers: Set[str]) -> str:
    """Say what the trust of one comment was decided from.

    Args:
        each: an issue comment.
        access: each asked author's permission.
        writers: the authors with write access.

    Returns:
        One line of the log.
    """
    login = login_of(each)
    word = "trusted" if trusted(each, writers) else "not trusted"
    return (
        f"comment {each.get('id')} by {login}: author_association "
        f"{association_of(each)}, permission {access.get(login, 'not asked')}: {word}"
    )


def trust_log(comments: str, permissions: Permissions) -> Sequence[str]:
    """Say, for each comment, the association and access its trust is read from.

    Args:
        comments: the comments answer.
        permissions: each asked login and the answer for it.

    Returns:
        One line for each comment, or one line that says the answers cannot be read.
    """
    try:
        access = access_of(permissions)
        writers = {k for k, v in access.items() if v in WRITERS}
        return [logged(c, access, writers) for c in joined(Source.COMMENTS, comments)]
    except Bad as bad:
        return [f"comments not read for trust: {bad}"]
