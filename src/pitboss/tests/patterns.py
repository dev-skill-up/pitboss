"""Assertions and builders the tests share, so each test says only what is its own."""

import json
from collections.abc import Mapping, Sequence
from typing import TypeVar

from hamcrest import assert_that, contains_string, equal_to, has_properties
from hamcrest import instance_of

from pitboss import actions, briefs, dispatch, hub, machine, parse
from pitboss import states as s
import pitboss.any_state as any_state
import pitboss.ticket_states as ticket_states
import pitboss.handles as handles
import pitboss.kinds as kinds
from pitboss.kinds import Action as Verb, Tag

from . import world
from .doubles import Answering, Recording, Result, Spy, Table, Writing, checked

Shape = TypeVar("Shape")


def state(**kw: object) -> s.PullState | kinds.Unparseable:
    """Parse a PR made by the world builder.

    Args:
        **kw: what ``world.pull_texts`` takes.

    Returns:
        The state.
    """
    return parse.pull(world.pull_texts(**kw), "o/r", 3)


def ran(
    do: kinds.Do, state: any_state.State, ask: actions.Ask = actions.Ask()
) -> Result:
    """Run an action against a spy.

    Args:
        do: the action.
        state: the state.
        ask: what the caller gives.

    Returns:
        The outcome and the writes.
    """
    spy = Spy()
    return dispatch.run(do, state, ask, spy), spy.recorded


def typed(found: object, kind: type | Tag) -> None:
    """Assert that a value is of a type, or a state has a tag.

    Args:
        found: the value.
        kind: the type, or the tag of a state.
    """
    if isinstance(kind, Tag):
        assert_that(getattr(found, "tag", None), equal_to(kind))
    else:
        assert_that(found, instance_of(kind))


def narrowed(found: object, cls: type[Shape], tag: Tag) -> Shape:
    """Assert that a state is of a class and carries a tag.

    Args:
        found: the state.
        cls: the class it must be.
        tag: the tag it must carry.

    Returns:
        The state, as an instance of the class.
    """
    assert isinstance(found, cls)
    assert_that(found, has_properties(tag=tag))
    return found


def same(found: object, wanted: object) -> None:
    """Assert that a value equals another.

    Args:
        found: the value.
        wanted: what it must equal.
    """
    assert_that(found, equal_to(wanted))


def has(text: str, part: str) -> None:
    """Assert that a text holds a part.

    Args:
        text: the text.
        part: what it must hold.
    """
    assert_that(text, contains_string(part))


def state_is(kind: Tag, **kw: object) -> None:
    """Assert that the world's PR, with some fields replaced, has a tag.

    Args:
        kind: the tag.
        **kw: what ``world.state`` takes.
    """
    typed(state(**kw), kind)


def done_with(done: object, seen: Sequence[object], wanted: Sequence[object]) -> None:
    """Assert that an action is done and what it wrote.

    Args:
        done: its outcome.
        seen: what it wrote.
        wanted: what it must have written.
    """
    typed(done, actions.Done)
    same(seen, wanted)


def moves(found: machine.Tagged, tag: Tag, do: Verb) -> None:
    """Assert that a state has a tag and that the machine's next action is ``do``.

    Args:
        found: the state.
        tag: the tag it must carry.
        do: the action.
    """
    typed(found, tag)
    next_is(found, do)


def next_is(found: machine.Tagged, do: kinds.Do) -> None:
    """Assert that the machine's rule for a state is an action.

    Args:
        found: the state.
        do: the action.
    """
    same(machine.next_rule(found).do, do)


def written(do: Verb, state: any_state.State, ask: actions.Ask | None = None) -> str:
    """Run an action and take the one comment it wrote.

    Args:
        do: the action.
        state: the state it is run on.
        ask: what the caller gives.

    Returns:
        The text of the comment.
    """
    _, wrote = ran(do, state, ask or actions.Ask())
    return wrote[0].text


def texts_of(do: kinds.Do, state: any_state.State, ask: actions.Ask) -> Sequence[str]:
    """Run an action and take the text of every comment it wrote.

    Args:
        do: the action.
        state: the state it is run on.
        ask: what the caller gives.

    Returns:
        The comments, in order.
    """
    _, wrote = ran(do, state, ask)
    return [w.text for w in wrote]


def why_is(found: object, source: kinds.Source, field: str) -> None:
    """Assert that an unparseable PR names a source and a field.

    Args:
        found: what the parser gave.
        source: the source it names.
        field: the field it names.
    """
    same(world.why(found), (source, field))


def rerun_of(state: any_state.State) -> Result:
    """Run the action that runs a check again.

    Args:
        state: the state.

    Returns:
        The outcome and the writes.
    """
    return ran(Verb.RERUN, state)


def world_pr() -> handles.Handle:
    """Read the PR the world builds.

    Returns:
        Its handle.
    """
    return narrowed(state(), s.Plain, Tag.MERGEABLE).pr


def planned(**over: object) -> s.PullState | kinds.Unparseable:
    """Read the world's PR whose Plan check has passed.

    Args:
        **over: fields of the PR to replace.

    Returns:
        The state.
    """
    return state(thread=[world.PLAN_OK], **over)


def plan_changes(text: str) -> actions.Ask:
    """An ask that grades the Plan as needing changes.

    Args:
        text: what the reviewer says.

    Returns:
        The ask.
    """
    return actions.Ask(text=text, plan=kinds.Grade.CHANGES_NEEDED)


def approving(text: str = "") -> actions.Ask:
    """An ask that grades the Execution as approved.

    Args:
        text: what the reviewer says.

    Returns:
        The ask.
    """
    return actions.Ask(
        text=text, plan=kinds.Grade.APPROVED, execution=(kinds.Grade.APPROVED,)
    )


def briefed(found: any_state.State, part: str) -> None:
    """Assert that the brief of a state holds a part.

    Args:
        found: the state.
        part: what the brief must hold.
    """
    has(briefs.brief(found), part)


def status_row(
    context: str, state: str, number: int = 1, **more: str
) -> Mapping[str, object]:
    """One commit status.

    Args:
        context: its context.
        state: what it says.
        number: its id.
        **more: further fields, as ``description`` and ``updated_at``.

    Returns:
        The row.
    """
    return {"id": number, "context": context, "state": state, **more}


def slurp_rows(key: str, *rows: Mapping[str, object]) -> str:
    """Rows of one key, as the slurped answer.

    Args:
        key: the key.
        *rows: the rows.

    Returns:
        The slurped text.
    """
    return json.dumps([{key: list(rows)}])


def slurp_statuses(*rows: Mapping[str, object]) -> str:
    """Commit statuses as the slurped combined status.

    Args:
        *rows: the statuses.

    Returns:
        The slurped text.
    """
    return slurp_rows("statuses", *rows)


def lines_with(text: str, word: str) -> Sequence[str]:
    """The lines of a text that hold a word.

    Args:
        text: the text.
        word: what a line must hold.

    Returns:
        The lines.
    """
    return [line for line in text.split("\n") if word in line]


def requiring(context: str) -> str:
    """The rules of a branch that require one check, as the slurped answer.

    Args:
        context: the check's context.

    Returns:
        The slurped text.
    """
    named = {"required_status_checks": [{"context": context}]}
    return json.dumps([[{"type": "required_status_checks", "parameters": named}]])


def rules_of(*kinds: str) -> str:
    """The rules of a branch, as the slurped answer.

    Args:
        *kinds: the type of each rule.

    Returns:
        The slurped text.
    """
    return json.dumps([[dict(type=kind) for kind in kinds]])


def calls_of(write: actions.Write) -> Sequence[Sequence[str]]:
    """Make a write through the edge and say what it asked of ``gh``.

    Args:
        write: the write.

    Returns:
        The calls.
    """
    table = Answering(inner=Table())
    hub.Github(_repo="o/r", _run=table).write(write)
    return table.written


def plan_only(text: str) -> actions.Ask:
    """An ask for a review of the Plan alone, with what the lint asks of a review.

    Args:
        text: what the reviewer says.

    Returns:
        The ask.
    """
    return checked(actions.Ask(text=text, plan=kinds.Grade.APPROVED))


def asked_with(runner: Writing, argument: str) -> None:
    """Assert that the last call a runner was given holds an argument.

    Args:
        runner: the runner.
        argument: what the call must hold.
    """
    same(argument in runner.written[-1], True)


def pushed_branch(runner: Recording) -> None:
    """Assert that the last call a ``git`` was given pushes the PR's branch.

    Args:
        runner: the runner.
    """
    same(["push", "origin", "HEAD:branch"] in runner.calls, True)


def read_filed(
    label: str = "", **over: object
) -> ticket_states.TicketState | kinds.Unparseable:
    """Read the issue of a ticket with some of its fields replaced.

    Args:
        label: the label it was filed with.
        **over: fields of the issue to replace.

    Returns:
        The state of the ticket.
    """
    write = actions.Write(do=Verb.FILE_TICKET, label=label)
    return world.read_back(world.as_issue(write, **over))
