"""The authors whose access the edge asks, and the log of each comment's trust.

``trust.py`` says why the access is asked (keyword: trust, pitboss#592).
"""

from collections.abc import Mapping, Sequence, Set

from .bad import Bad, Fields
from .kinds import Source
from .reading import joined
from .thread import TRUSTED, association_of, login_of, trusted
from .trust import Permissions, permission_of, vouched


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
    return [x for x in dict.fromkeys(found) if x]


def access_line(login: str, text: str) -> tuple[str, Set[str]]:
    """Read one asked author's access for the log.

    Args:
        login: the author.
        text: the answer for it.

    Returns:
        The permission, or why it was not read, and the author when a writer.
    """
    try:
        return permission_of(text), vouched([(login, text)])
    except Bad as bad:
        return f"not read ({bad})", set()


def logged(each: Fields, access: Mapping[str, str], writers: Set[str]) -> str:
    """Say what the trust of one comment was decided from.

    Args:
        each: an issue comment.
        access: each asked author's permission, or why it was not read.
        writers: the authors with write access.

    Returns:
        One line of the log.
    """
    try:
        login = login_of(each)
        word = "trusted" if trusted(each, writers) else "not trusted"
        said = association_of(each)
    except Bad as bad:
        return f"comment {each.get('id')}: not read for trust: {bad}"
    return (
        f"comment {each.get('id')} by {login or '(no user)'}: author_association "
        f"{said}, permission {access.get(login, 'not asked')}: {word}"
    )


def trust_log(comments: str, permissions: Permissions) -> Sequence[str]:
    """Say, for each comment, the association and access its trust is read from.

    Args:
        comments: the comments answer.
        permissions: each asked login and the answer for it.

    Returns:
        One line for each comment; one line when the comments cannot be read.
    """
    try:
        found = joined(Source.COMMENTS, comments)
    except Bad as bad:
        return [f"comments not read for trust: {bad}"]
    read = {login: access_line(login, text) for login, text in permissions}
    access = {k: v[0] for k, v in read.items()}
    writers = {w for _, ws in read.values() for w in ws}
    return [logged(c, access, writers) for c in found]
