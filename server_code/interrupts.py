"""Interrupt rendezvous. Anvil-runtime-safe (no annotations)."""

import contextvars
import json
import math
import re
import threading
import time
import uuid
from operator import ge, gt, le, lt

import anvil.server


from . import registry, sessions, tables
from .interrupt_shape import describe_interrupt, schema_for
from .server_context import on_anvil_server

# Set by the runner around a streamed turn so a session-less interrupt handler
# (constructed at agent-definition time) can resolve the live session at call
# time. Contextvars propagate on the main path; threading.local is a fallback for
# Anvil background tasks where contextvar propagation can be unreliable.
_active_session = contextvars.ContextVar("maivn_active_session", default=None)
_active_scope = contextvars.ContextVar("maivn_active_scope", default=None)
_thread_session = threading.local()
_thread_scope = threading.local()


def set_active_session(session_id, scope=None):
    _thread_session.id = session_id
    _thread_scope.scope = scope
    return _active_session.set(session_id), _active_scope.set(scope)


def reset_active_session(token):
    _thread_session.id = None
    _thread_scope.scope = None
    if isinstance(token, tuple):
        session_token, scope_token = token
        _active_scope.reset(scope_token)
        _active_session.reset(session_token)
        return
    _active_session.reset(token)


def active_session():
    sid = _active_session.get()
    if sid is not None:
        return sid
    return getattr(_thread_session, "id", None)


def active_scope():
    scope = _active_scope.get()
    if scope is not None:
        return scope
    return getattr(_thread_scope, "scope", None)


def make_anvil_interrupt_handler(
    session_id=None,
    *,
    scope=None,
    thread_id=None,
    interrupt_id=None,
    prompt="",
    input_type="text",
    choices=None,
    is_private=False,
    options=None,
    header=None,
    explanation=None,
    multi_select=False,
    response_schema=None,
    poll_seconds=0.5,
    timeout_seconds=600.0,
):
    """Return a blocking SDK input handler; the SDK submits the returned answer.

    scope and thread_id remain accepted for compatibility with existing wiring.
    ``options`` (``{"label", "description", "value"}`` dicts), ``header``,
    ``explanation``, ``multi_select`` and a full ``response_schema`` describe the
    question the way an agent follow-up does, so the browser shows the matching
    control. The answer is checked against the schema before the SDK receives it.
    """

    @on_anvil_server
    def handler(handler_prompt):
        sid = session_id or active_session()
        if sid is None:
            raise RuntimeError("No active mAIvn session for interrupt")
        if tables.read_session(sid).get("status") == "cancelled":
            raise RuntimeError("Session cancelled")
        iid = interrupt_id or str(uuid.uuid4())
        if not tables.interrupt_exists(sid, iid):
            schema = dict(response_schema or {}) or schema_for(input_type, choices, multi_select)
            spec = describe_interrupt(
                {
                    "interrupt_id": iid,
                    "prompt": handler_prompt or prompt,
                    "input_type": input_type,
                    "choices": choices,
                    "options": options,
                    "header": header,
                    "explanation": explanation,
                    "multi_select": multi_select,
                    "is_private": is_private,
                    "kind": "tool_argument",
                },
                schema,
            )
            tables.record_interrupt(
                sid, iid, "tool_argument", thread_id or sid, response_schema=schema
            )
            tables.put_interrupt(
                sid,
                interrupt_id=iid,
                prompt=spec["prompt"],
                input_type=input_type,
                choices=spec.get("choices"),
                is_private=is_private,
            )
            tables.append_next_event(sid, kind="interrupt_required", payload={"data": spec})
        try:
            return _wait_for_interrupt_response(
                sid,
                iid,
                poll_seconds=poll_seconds,
                timeout_seconds=timeout_seconds,
            )
        finally:
            tables.clear_remote_interrupt(sid, iid)

    return handler


def _wait_for_interrupt_response(session_id, interrupt_id, *, poll_seconds, timeout_seconds):
    deadline = time.monotonic() + timeout_seconds
    while True:
        if tables.read_session(session_id).get("status") == "cancelled":
            tables.clear_interrupt(session_id, interrupt_id)
            raise RuntimeError("Session cancelled")
        response = tables.read_interrupt_response(session_id, interrupt_id)
        if response is not None:
            tables.clear_interrupt(session_id, interrupt_id)
            return response
        if time.monotonic() >= deadline:
            tables.clear_interrupt(session_id, interrupt_id)
            message = f"Interrupt {interrupt_id} timed out"
            raise TimeoutError(message)
        time.sleep(poll_seconds)


RPC_SUBMIT_INTERRUPT = "maivn_submit_interrupt"


@anvil.server.callable(RPC_SUBMIT_INTERRUPT)
def submit_interrupt(*, session_id, session_secret, interrupt_id, response):
    state = sessions.authorize(session_id, session_secret)
    pending = state.get("interrupts", {}).get(interrupt_id)
    if tables.interrupt_exists(session_id, interrupt_id):
        answer = _typed_answer(response, pending.get("response_schema", {}) if pending else {})
        tables.write_interrupt_response(session_id, interrupt_id, answer)
        return None
    if not pending:
        raise ValueError("Unknown interrupt")
    kind = pending.get("kind")
    if kind not in ("tool_approval", "tool_argument", "agent_followup"):
        raise ValueError("This interrupt type is not supported")
    schema = pending.get("response_schema", {})
    if kind == "tool_approval":
        schema = {**schema, "type": "boolean"}  # An approval is always a yes or a no.
    answer = _typed_answer(response, schema)
    client = registry.interrupt_client(state["agent_key"])
    if client is None:
        raise RuntimeError("No SDK interrupt client configured for this agent")
    thread_id = pending["thread_id"]
    responder = f"anvil-session:{session_id}"
    try:
        if kind == "tool_approval":
            from maivn import ApprovalDecision

            client.submit_approval(
                thread_id,
                interrupt_id,
                decision=ApprovalDecision(approved=answer is True, decided_by=responder),
            )
        else:
            client.submit_interrupt_response(
                thread_id, interrupt_id, answer=answer, responded_by=responder, surface="sdk"
            )
    except Exception:
        raise RuntimeError("Unable to submit interrupt response") from None
    tables.clear_remote_interrupt(session_id, interrupt_id)
    return None


@anvil.server.callable("submit_interrupt")
def submit_interrupt_legacy(**kwargs):
    return submit_interrupt(**kwargs)


class InvalidInterruptAnswer(anvil.server.AnvilWrappedError, ValueError):
    """A validation failure the browser can show without exposing the answer."""


def _invalid(reason, location="answer"):
    raise InvalidInterruptAnswer(f"Invalid interrupt answer: {location} {reason}.")


def _typed_answer(value, schema):
    """Parse the browser's answer string, then validate native JSON values."""
    schema_type = schema.get("type")
    if schema_type == "boolean" and isinstance(value, str):
        normalized = value.strip().casefold()
        if normalized in ("yes", "y", "true", "1"):
            value = True
        elif normalized in ("no", "n", "false", "0"):
            value = False
    elif schema_type in ("number", "integer", "array", "object", "null") and isinstance(value, str):
        try:
            value = json.loads(value)
        except ValueError:
            _invalid(f"must be valid JSON of type {schema_type}")
    _validate_answer(value, schema)
    return value


def _json_equal(left, right):
    # Python compares False == 0 and True == 1, including inside containers.
    if isinstance(left, bool) != isinstance(right, bool):
        return False
    if isinstance(left, list) and isinstance(right, list):
        return len(left) == len(right) and all(
            _json_equal(a, b) for a, b in zip(left, right, strict=True)
        )
    if isinstance(left, dict) and isinstance(right, dict):
        return left.keys() == right.keys() and all(
            _json_equal(v, right[k]) for k, v in left.items()
        )
    return left == right


def _validate_limits(value, schema, location, checks):
    for key, compare, requirement in checks:
        limit = schema.get(key)
        if limit is not None and not compare(value, limit):
            _invalid(requirement.format(limit), location)


def _validate_answer(value, schema, location="answer", depth=0):
    if depth > 40:
        _invalid("is nested too deeply", location)
    number = type(value) in (int, float)
    schema_type = schema.get("type")
    valid = {
        "boolean": isinstance(value, bool),
        "string": isinstance(value, str),
        "integer": type(value) is int,
        "number": number,
        "array": isinstance(value, list),
        "object": isinstance(value, dict),
        "null": value is None,
    }
    if schema_type:
        types = schema_type if isinstance(schema_type, list) else [schema_type]
        if not any(valid.get(kind, False) for kind in types):
            allowed = " or ".join(kind for kind in types if kind in valid)
            _invalid(
                f"must be of type {allowed}" if allowed else "has an unsupported type", location
            )
    if "enum" in schema and not any(_json_equal(value, choice) for choice in schema["enum"]):
        _invalid("must be one of the allowed choices", location)
    if "const" in schema and not _json_equal(value, schema["const"]):
        _invalid("must match the required value", location)

    if number:
        if isinstance(value, float) and not math.isfinite(value):
            _invalid("must be a finite number", location)
        _validate_limits(
            value,
            schema,
            location,
            (
                ("minimum", ge, "must be at least {}"),
                ("maximum", le, "must be at most {}"),
                ("exclusiveMinimum", gt, "must be greater than {}"),
                ("exclusiveMaximum", lt, "must be less than {}"),
            ),
        )
    elif isinstance(value, str):
        _validate_limits(
            len(value),
            schema,
            location,
            (
                ("minLength", ge, "must have at least {} characters"),
                ("maxLength", le, "must have at most {} characters"),
            ),
        )
        if "pattern" in schema and not re.search(schema["pattern"], value):
            _invalid("must match the requested format", location)
    elif isinstance(value, list):
        _validate_limits(
            len(value),
            schema,
            location,
            (
                ("minItems", ge, "must contain at least {} items"),
                ("maxItems", le, "must contain at most {} items"),
            ),
        )
        items = schema.get("items")
        for index, item in enumerate(value, start=1):
            _validate_answer(
                item,
                items if isinstance(items, dict) else {},
                f"{location}, item {index}",
                depth + 1,
            )
    elif isinstance(value, dict):
        _validate_limits(
            len(value),
            schema,
            location,
            (
                ("minProperties", ge, "must contain at least {} fields"),
                ("maxProperties", le, "must contain at most {} fields"),
            ),
        )
        properties = schema.get("properties") or {}
        extra = schema.get("additionalProperties", True)
        for name in schema.get("required") or ():
            if name not in value:
                _invalid(f"is missing required field '{name}'", location)
        for name, item in value.items():
            if name in properties:
                field_schema, field_location = properties[name], f"{location}, field '{name}'"
            else:
                if extra is False:
                    _invalid("contains a field that was not requested", location)
                field_schema, field_location = extra, f"{location}, additional field"
            _validate_answer(
                item,
                field_schema if isinstance(field_schema, dict) else {},
                field_location,
                depth + 1,
            )
