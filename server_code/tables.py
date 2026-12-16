"""Data Table helpers. Anvil-runtime-safe (no annotations)."""

import json
import time
from datetime import datetime, timedelta, timezone

import anvil.tables
from anvil.tables import app_tables, order_by, query

_OWNER_SEQ = 0
_OWNER_KIND = "_session_owner"
_transaction = getattr(anvil.tables, "in_transaction", lambda fn: fn)


def append_event(session_id, *, seq, kind, payload):
    app_tables.maivn_events.add_row(
        session_id=session_id,
        seq=seq,
        kind=kind,
        payload=payload,
        created=datetime.now(timezone.utc),
    )


def read_events(session_id, *, after_seq, limit=500):
    if type(after_seq) is not int or type(limit) is not int or limit < 1:
        raise ValueError("Invalid event cursor or page size")
    # Sequence zero is reserved for internal rows, even with a negative cursor.
    rows = app_tables.maivn_events.search(
        order_by("seq"), session_id=session_id, seq=query.greater_than(max(0, after_seq))
    )[: min(limit, 500)]
    return [
        {"seq": r["seq"], "kind": r["kind"], "payload": r["payload"]}
        for r in rows
        if r["kind"] != _OWNER_KIND
    ]


def delete_session(session_id):
    for r in list(app_tables.maivn_events.search(session_id=session_id)):
        r.delete()
    for r in list(app_tables.maivn_io.search(session_id=session_id)):
        r.delete()


def expire_showcase_history():
    """Only the public showcase calls this, after publishing a run's result."""
    from .config import is_showcase
    from .drain import _task_ended

    if not is_showcase():
        return
    cutoff = datetime.now(timezone.utc) - timedelta(days=1)
    owners = app_tables.maivn_events.search(
        order_by("created"), kind=_OWNER_KIND, created=query.less_than(cutoff)
    )[:20]
    for owner in owners:
        state = owner["payload"]
        ended = _task_ended(state)
        _expire_owner(owner["session_id"], cutoff, state.get("task_id") if ended else None)
    # A budget row covers a full UTC day. Retain it through the following day
    # so a late usage callback can still settle a run spanning midnight.
    old_budgets = app_tables.maivn_events.search(
        kind="_showcase_budget", created=query.less_than(cutoff - timedelta(days=1))
    )[:5]
    for budget in old_budgets:
        budget.delete()


@_transaction
def _expire_owner(session_id, cutoff, ended_task):
    row = _owner_row(session_id)
    if row is None or row["created"] >= cutoff:
        return
    state = row["payload"]
    if state.get("status") == "running" and (not ended_task or state.get("task_id") != ended_task):
        # Revisit live or unverifiable tasks later without starving the next batch.
        row["created"] = datetime.now(timezone.utc)
        return
    delete_session(session_id)


def _owner_row(session_id):
    return app_tables.maivn_events.get(session_id=session_id, kind=_OWNER_KIND)


_SKIP = object()


def _mutate_owner(session_id, fn, missing="ignore"):
    """Copy the owner row's payload, let ``fn(state)`` change it, write it back.

    ``fn`` may return ``_SKIP`` to leave the row unwritten; any other return value
    is passed back. A missing row raises when ``missing == "raise"``; otherwise
    nothing runs and ``None`` is returned.
    """
    row = _owner_row(session_id)
    if row is None:
        if missing == "raise":
            raise ValueError("Unknown session")
        return None
    state = dict(row["payload"])
    result = fn(state)
    if result is not _SKIP:
        state["last_activity"] = time.time()
        row.update(payload=state, created=datetime.now(timezone.utc))
    return result


def read_session(session_id):
    row = _owner_row(session_id)
    return dict(row["payload"]) if row is not None else {}


@_transaction
def update_session(session_id, **fields):
    _mutate_owner(session_id, lambda state: state.update(fields))


@_transaction
def claim_session(session_id, *, run_id=None, new_owner=None, agent_key=None):

    def claim(state):
        if state.get("status") in ("running", "cancelled"):
            raise RuntimeError("Session is already running or cancelled")
        state.update(
            status="running",
            task_id=None,
            sdk_session_id=None,
            run_id=run_id,
            worker_started=False,
            interrupts={},
        )

    if new_owner is None:
        _mutate_owner(session_id, claim, missing="raise")
        return

    # Create the owner and its first run together. Never overwrite another
    # session on a collision or re-read our own insert just to mark it running.
    if _owner_row(session_id) is not None:
        raise RuntimeError("Session already exists")
    state = {
        "owner_id": new_owner,
        "agent_key": agent_key,
        "last_activity": time.time(),
        "event_seq": _OWNER_SEQ,
    }
    claim(state)
    append_event(session_id, seq=_OWNER_SEQ, kind=_OWNER_KIND, payload=state)


@_transaction
def set_task_id(session_id, task_id, *, run_id=None):

    def set_id(state):
        if run_id and state.get("run_id") != run_id:
            return _SKIP
        state["task_id"] = task_id
        return state.get("status") == "cancelled" and not state.get("worker_started")

    return _mutate_owner(session_id, set_id, missing="raise") is True


@_transaction
def mark_worker_started(session_id, run_id):
    def mark(state):
        if (
            state.get("run_id") != run_id
            or state.get("status") != "running"
            or state.get("worker_started")
        ):
            return _SKIP
        state["worker_started"] = True
        return True

    return _mutate_owner(session_id, mark) is True


@_transaction
def bind_sdk_session(session_id, sdk_session_id, *, run_id=None):
    def bind(state):
        if state.get("status") == "cancelled" or (
            run_id and (state.get("run_id") != run_id or state.get("status") != "running")
        ):
            return _SKIP
        state["sdk_session_id"] = sdk_session_id
        return True

    result = _mutate_owner(session_id, bind)
    return result is True or (not run_id and result is None)


@_transaction
def finish_session(session_id, status, *, events=(), expected_task=None, run_id=None):
    """Mark the run finished and write its held-back final events in the same step."""
    events = list(events)
    row = _owner_row(session_id)
    state = dict(row["payload"]) if row is not None else {}
    if state.get("status") == "cancelled" or (
        run_id and (state.get("run_id") != run_id or state.get("status") != "running")
    ):
        return False
    if expected_task is not None and (
        state.get("task_id") != expected_task or state.get("status") != "running"
    ):
        return False
    state.update(status=status, interrupts={}, last_activity=time.time())
    first_seq = _allocate(session_id, state, len(events)) if events else 0
    if row is not None:
        row.update(payload=state, created=datetime.now(timezone.utc))
    for seq, (kind, payload) in enumerate(events, first_seq):
        append_event(session_id, seq=seq, kind=kind, payload=payload)
    if expected_task is not None:
        for interrupt in list(app_tables.maivn_io.search(session_id=session_id)):
            interrupt.delete()
    return True


@_transaction
def cancel_session(session_id):

    def cancel(state):
        # A final answer can commit while the browser is retrying a lost poll.
        # Decide under the same transaction as finish_session.
        if state.get("status") in ("complete", "failed"):
            return _SKIP
        if state.get("status") != "cancelled":
            seq = _allocate(session_id, state)
            append_event(
                session_id,
                seq=seq,
                kind="error",
                payload={"data": {"message": "Session cancelled."}},
            )
            state.update(status="cancelled", event_seq=seq)
        state["interrupts"] = {}
        return state

    state = _mutate_owner(session_id, cancel, missing="raise")
    if state is _SKIP:
        return None
    assert isinstance(state, dict)  # missing="raise" guarantees an owner row
    for interrupt in list(app_tables.maivn_io.search(session_id=session_id)):
        interrupt.delete()
    return state


@_transaction
def record_interrupt(session_id, interrupt_id, kind, thread_id, *, response_schema=None):

    def record(state):
        if state.get("status") == "cancelled":
            return _SKIP
        pending = dict(state.get("interrupts", {}))
        pending[interrupt_id] = {
            "kind": kind,
            "thread_id": thread_id,
            "response_schema": response_schema or {},
        }
        state["interrupts"] = pending

    _mutate_owner(session_id, record)


@_transaction
def clear_remote_interrupt(session_id, interrupt_id):

    def clear(state):
        pending = dict(state.get("interrupts", {}))
        pending.pop(interrupt_id, None)
        state["interrupts"] = pending

    _mutate_owner(session_id, clear)


def next_event_seq(session_id):
    latest = app_tables.maivn_events.search(
        order_by("seq", ascending=False), session_id=session_id
    )[:1]
    # A limited Anvil search can return a single-pass iterator, even for [:1].
    for row in latest:
        return row["seq"] + 1
    return 1


def _allocate(session_id, state, count=1):
    # All writers (including interrupts and cancellation) share the transaction
    # on the owner row. Old sessions need one descending lookup to seed it.
    last = state.get("event_seq")
    first = last + 1 if last is not None else next_event_seq(session_id)
    state["event_seq"] = first + count - 1
    return first


@_transaction
def append_next_event(session_id, *, kind, payload, run_id=None):
    def bump(state):
        if state.get("status") == "cancelled" or (
            run_id and (state.get("run_id") != run_id or state.get("status") != "running")
        ):
            return _SKIP
        return _allocate(session_id, state)

    seq = _mutate_owner(session_id, bump)
    if seq is _SKIP or (run_id and seq is None):
        return None
    if seq is None:
        seq = next_event_seq(session_id)
    append_event(session_id, seq=seq, kind=kind, payload=payload)
    return seq


# MARK: Session ownership


def bind_session_owner(session_id, owner_id, agent_key=None):
    previous = _owner_row(session_id)
    if previous is not None:
        previous.delete()
    payload = {"owner_id": owner_id}
    if agent_key is not None:
        payload["agent_key"] = agent_key
    append_event(
        session_id,
        seq=_OWNER_SEQ,
        kind=_OWNER_KIND,
        payload=payload,
    )


def _owner_field(session_id, key):
    value = read_session(session_id).get(key)
    return str(value) if value is not None else None


def read_session_owner(session_id):
    return _owner_field(session_id, "owner_id")


def read_session_agent_key(session_id):
    return _owner_field(session_id, "agent_key")


def reset_session_owners():
    for r in list(app_tables.maivn_events.search()):
        if r["kind"] == _OWNER_KIND:
            r.delete()


# MARK: Interrupt I/O helpers


@_transaction
def put_interrupt(
    session_id,
    *,
    interrupt_id,
    prompt,
    input_type,
    choices,
    is_private=False,
):

    def bump(state):
        if state.get("status") == "cancelled":
            return _SKIP
        # Writing the owner row makes concurrent cancellation conflict and retry.
        state["io_revision"] = state.get("io_revision", 0) + 1

    if _mutate_owner(session_id, bump) is _SKIP:
        return
    app_tables.maivn_io.add_row(
        session_id=session_id,
        interrupt_id=interrupt_id,
        prompt=prompt,
        input_type=input_type,
        choices=choices,
        response=None,
        status="pending",
        is_private=is_private,
    )


def _io_row(session_id, interrupt_id):
    for r in app_tables.maivn_io.search(session_id=session_id):
        if r["interrupt_id"] == interrupt_id:
            return r
    return None


def interrupt_exists(session_id, interrupt_id):
    return _io_row(session_id, interrupt_id) is not None


def write_interrupt_response(session_id, interrupt_id, response):
    row = _io_row(session_id, interrupt_id)
    if row is not None:
        row["response"] = json.dumps(response)
        row["status"] = "answered"


def read_interrupt_response(session_id, interrupt_id):
    row = _io_row(session_id, interrupt_id)
    if row is None:
        return None
    response = row["response"]
    return json.loads(response) if response is not None else None


def is_interrupt_private(session_id, interrupt_id):
    row = _io_row(session_id, interrupt_id)
    return bool(row["is_private"]) if row is not None else False


def clear_interrupt(session_id, interrupt_id):
    row = _io_row(session_id, interrupt_id)
    if row is not None:
        row.delete()
