"""Builders of the text GitHub gives, for the tests."""

import json
from collections.abc import Sequence

from pitboss import digests, parse
from pitboss import states as s

HEAD = "a" * 40
BODY = "## Plan\nDo it\n## Execution\nDone\nFixes #7\n"
PLAN = digests.plan_digests(BODY)[0]


def pull(**over: object) -> str:
    """A PR answer.

    Args:
        **over: fields to replace.

    Returns:
        The slurped text.
    """
    data: dict[str, object] = {
        "number": 3,
        "draft": False,
        "mergeable_state": "clean",
        "body": BODY,
        "labels": [],
        "head": {"sha": HEAD, "ref": "branch"},
        "base": {"ref": "main"},
    }
    return json.dumps([{**data, **over}])


def comments(*bodies: str, who: str = "OWNER") -> str:
    """Comments of one author association.

    Args:
        *bodies: the comment texts.
        who: the association.

    Returns:
        The slurped text.
    """
    return json.dumps([[{"author_association": who, "body": b} for b in bodies]])


def checks(*each: tuple[str, str, str | None]) -> str:
    """Check runs.

    Args:
        *each: name, status, conclusion.

    Returns:
        The slurped text.
    """
    runs = [
        {"id": i, "name": n, "status": s, "conclusion": c}
        for i, (n, s, c) in enumerate(each, 1)
    ]
    return json.dumps([{"check_runs": runs}])  # noqa: SLD801


def files(*names: str) -> str:
    """Changed files.

    Args:
        *names: the paths.

    Returns:
        The slurped text.
    """
    return json.dumps([[{"filename": n} for n in names]])


def review(
    plan: str | None = "approved",
    execution: str | None = "approved",
    head: str = HEAD,
    digest: str = PLAN,
) -> str:
    """A review comment.

    Args:
        plan: the Plan grade, None for no line.
        execution: the Execution grade, None for no line.
        head: the head it names.
        digest: the Plan digest it records.

    Returns:
        The comment.
    """
    lines = [f"Independent review (x) of head {head}: approved"]
    lines += [f"Plan: {plan}"] if plan else []
    lines += [f"Verdict: {execution}"] if execution else []
    lines += [f"Plan-digest: {digest}"] if digest else []
    return "\n".join([*lines, "", "because"])


PLAN_OK = f"Plan check\nPlan check: ok\nPlan-digest: {PLAN}"
PLAN_NO = f"Plan check\nPlan check: refused\nPlan-digest: {PLAN}\n\nthin"
GREEN = (("ci", "completed", "success"),)


def texts(
    thread: Sequence[str] = (PLAN_OK, review()),
    run: Sequence[tuple[str, str, str | None]] = GREEN,
    changed: Sequence[str] = ("src/a.py",),
    **over: object,
) -> parse.Texts:
    """The answers for one PR.

    Args:
        thread: its trusted comments.
        run: its check runs.
        changed: its files.
        **over: fields of the PR to replace; ``checks`` and ``statuses`` are the
            text of those answers.

    Returns:
        The texts.
    """
    extra = {k: str(over.pop(k)) for k in ("statuses", "checks", "rules") if k in over}
    inputs = over.pop("inputs", ())
    return parse.Texts(
        pull=pull(**over),
        comments=comments(*thread),
        checks=extra.get("checks", checks(*run)),
        files=files(*changed),
        statuses=extra.get("statuses", "[]"),
        rules=extra.get("rules", "[]"),
        inputs=inputs,  # type: ignore[arg-type]
    )


def state(**kw: object) -> s.PullState | s.Unparseable:
    """Parse a PR made by the world builder.

    Args:
        **kw: what ``world.texts`` takes.

    Returns:
        The state.
    """
    return parse.pull(texts(**kw), "o/r", 3)  # type: ignore[arg-type]


def why(found: object) -> tuple[s.Source, str]:
    """Say what an Unparseable names.

    Args:
        found: an Unparseable.

    Returns:
        Its source and field.
    """
    assert isinstance(found, s.Unparseable)
    return found.source, found.field
