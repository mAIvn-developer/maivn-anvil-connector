from __future__ import annotations

import pytest
from maivn import ApprovalDecision
from maivn_anvil_connector import interrupts, registry, sessions, tables
from maivn_anvil_connector.drain import NotAuthorizedError


class _ApprovalScope:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, ApprovalDecision]] = []

    def submit_approval(
        self, thread_id: str, interrupt_id: str, *, decision: ApprovalDecision
    ) -> dict[str, str]:
        self.calls.append((thread_id, interrupt_id, decision))
        return {"thread_id": thread_id, "interrupt_id": interrupt_id}


def test_handler_submits_approval_after_submitted_response() -> None:
    sessions.reset()
    scope = _ApprovalScope()
    sessions.bind_owner("s1", "secret-A")
    tables.put_interrupt("s1", interrupt_id="i1", prompt="Name?", input_type="text", choices=None)
    tables.write_interrupt_response("s1", "i1", "yes")

    handler = interrupts.make_anvil_interrupt_handler(
        "s1", scope=scope, thread_id="thr-1", interrupt_id="i1", poll_seconds=0
    )
    assert handler("Approve?") == "yes"
    assert scope.calls == []


def test_private_response_is_deleted_after_consume() -> None:
    sessions.reset()
    scope = _ApprovalScope()
    sessions.bind_owner("s1", "secret-A")
    tables.put_interrupt(
        "s1", interrupt_id="i2", prompt="SSN?", input_type="text", choices=None, is_private=True
    )
    tables.write_interrupt_response("s1", "i2", "Approved because policy matched")

    handler = interrupts.make_anvil_interrupt_handler(
        "s1", scope=scope, thread_id="thr-2", interrupt_id="i2", poll_seconds=0
    )
    handler("Approve?")
    assert tables.read_interrupt_response("s1", "i2") is None
    assert scope.calls == []


def test_submit_writes_response_for_local_handler_row() -> None:
    registry.reset()
    sessions.reset()
    scope = _ApprovalScope()
    registry.register_agent("demo", scope)
    sessions.bind_owner("s1", "secret-A", agent_key="demo")
    tables.put_interrupt("s1", interrupt_id="i1", prompt="?", input_type="boolean", choices=None)

    interrupts.submit_interrupt(
        session_id="s1", session_secret="secret-A", interrupt_id="i1", response="yes"
    )

    assert tables.read_interrupt_response("s1", "i1") == "yes"
    assert scope.calls == []


def test_submit_rejects_wrong_secret() -> None:
    sessions.reset()
    sessions.bind_owner("s9", "secret-A")
    tables.put_interrupt("s9", interrupt_id="i9", prompt="?", input_type="text", choices=None)

    with pytest.raises(NotAuthorizedError):
        interrupts.submit_interrupt(
            session_id="s9", session_secret="wrong-secret", interrupt_id="i9", response="x"
        )


def test_unknown_interrupt_cannot_submit_approval() -> None:
    registry.register_agent("demo", _ApprovalScope())
    sessions.bind_owner("s1", "secret-A", agent_key="demo")
    with pytest.raises(ValueError, match="Unknown interrupt"):
        interrupts.submit_interrupt(
            session_id="s1", session_secret="secret-A", interrupt_id="unknown", response=True
        )


def test_boolean_interrupt_response_round_trips() -> None:
    tables.put_interrupt("s1", interrupt_id="i1", prompt="?", input_type="boolean", choices=None)
    tables.write_interrupt_response("s1", "i1", False)
    assert tables.read_interrupt_response("s1", "i1") is False
    assert isinstance(
        next(iter(tables.app_tables.maivn_io.search(session_id="s1")))["response"], str
    )


class _InterruptClient:
    def __init__(self):
        self.calls = []

    def submit_interrupt_response(self, thread_id, checkpoint_id, *, answer, responded_by, surface):
        self.calls.append((thread_id, checkpoint_id, answer, responded_by, surface))
        return {"accepted": True}

    def submit_approval(self, thread_id, checkpoint_id, *, decision):
        self.calls.append((thread_id, checkpoint_id, decision))
        return {"accepted": True}


@pytest.mark.parametrize(
    ("kind", "schema", "response", "answer"),
    [
        ("tool_argument", {"type": "string"}, "hello", "hello"),
        ("agent_followup", {"type": "string", "enum": ["east", "west"]}, "west", "west"),
    ],
)
def test_canonical_interrupt_routes_typed_answer(kind, schema, response, answer) -> None:
    client = _InterruptClient()
    registry.register_agent("demo", _ApprovalScope(), interrupt_client=client)
    sessions.bind_owner("s1", "secret-A", agent_key="demo")
    tables.record_interrupt("s1", "checkpoint", kind, "thread-real", response_schema=schema)
    interrupts.submit_interrupt(
        session_id="s1", session_secret="secret-A", interrupt_id="checkpoint", response=response
    )
    assert client.calls == [("thread-real", "checkpoint", answer, "anvil-session:s1", "sdk")]
    assert "checkpoint" not in tables.read_session("s1").get("interrupts", {})


@pytest.mark.parametrize(("response", "approved"), [("yes", True), ("no", False)])
def test_canonical_tool_approval_uses_sdk_approval_endpoint(response, approved) -> None:
    client = _InterruptClient()
    registry.register_agent("demo", _ApprovalScope(), interrupt_client=client)
    sessions.bind_owner("s1", "secret-A", agent_key="demo")
    tables.record_interrupt("s1", "checkpoint", "tool_approval", "thread-real")

    interrupts.submit_interrupt(
        session_id="s1", session_secret="secret-A", interrupt_id="checkpoint", response=response
    )

    decision = ApprovalDecision(approved=approved, decided_by="anvil-session:s1")
    assert client.calls == [("thread-real", "checkpoint", decision)]
    assert "checkpoint" not in tables.read_session("s1").get("interrupts", {})


def test_invalid_tool_approval_stays_pending() -> None:
    client = _InterruptClient()
    registry.register_agent("demo", _ApprovalScope(), interrupt_client=client)
    sessions.bind_owner("s1", "secret-A", agent_key="demo")
    tables.record_interrupt("s1", "checkpoint", "tool_approval", "thread-real")

    with pytest.raises(ValueError, match="Invalid interrupt answer"):
        interrupts.submit_interrupt(
            session_id="s1", session_secret="secret-A", interrupt_id="checkpoint", response="maybe"
        )

    assert client.calls == []
    assert "checkpoint" in tables.read_session("s1")["interrupts"]


def test_local_private_interrupt_marks_the_prompt_and_discards_the_answer(monkeypatch) -> None:
    from maivn_anvil_connector import drain

    registry.register_agent("demo", _ApprovalScope(), interrupt_mode="local")
    sessions.bind_owner("s1", "secret-A", agent_key="demo")
    read_response = tables.read_interrupt_response

    def answer(session_id, interrupt_id):
        interrupts.submit_interrupt(
            session_id=session_id,
            session_secret="secret-A",
            interrupt_id=interrupt_id,
            response="a private value",
        )
        return read_response(session_id, interrupt_id)

    monkeypatch.setattr(tables, "read_interrupt_response", answer)
    handler = interrupts.make_anvil_interrupt_handler(
        "s1", interrupt_id="private", is_private=True, poll_seconds=0
    )
    assert handler("Private response?") == "a private value"

    rows = drain.drain_events(session_id="s1", session_secret="secret-A", after_seq=0)
    assert rows[0]["payload"]["data"]["is_private"] is True
    assert "a private value" not in repr(rows)
    assert not tables.interrupt_exists("s1", "private")


def test_invalid_choice_is_not_submitted() -> None:
    client = _InterruptClient()
    registry.register_agent("demo", _ApprovalScope(), interrupt_client=client)
    sessions.bind_owner("s1", "secret-A", agent_key="demo")
    tables.record_interrupt(
        "s1",
        "checkpoint",
        "agent_followup",
        "thread",
        response_schema={"type": "string", "enum": ["east", "west"]},
    )
    with pytest.raises(ValueError):
        interrupts.submit_interrupt(
            session_id="s1", session_secret="secret-A", interrupt_id="checkpoint", response="north"
        )
    assert client.calls == []


def test_local_sdk_handler_owns_one_prompt_and_returns_answer(monkeypatch) -> None:
    registry.register_agent("demo", _ApprovalScope(), interrupt_mode="local")
    sessions.bind_owner("s1", "secret-A", agent_key="demo")
    from types import SimpleNamespace

    from maivn_anvil_connector import runner

    event = SimpleNamespace(
        type="interrupt_required",
        session_id="sdk",
        payload={
            "interrupt": {
                "checkpoint_id": "check",
                "thread_id": "thread",
                "kind": "tool_argument",
                "question": "Name?",
                "response_schema": {"type": "string"},
            }
        },
    )
    assert runner._record_event("s1", event) is False
    assert not tables.interrupt_exists("s1", "check")
    monkeypatch.setattr(tables, "read_interrupt_response", lambda *args: "Ada")
    handler = interrupts.make_anvil_interrupt_handler("s1", interrupt_id="local", poll_seconds=0)
    assert handler("Name?") == "Ada"
    assert not tables.interrupt_exists("s1", "local")
    rows = tables.read_events("s1", after_seq=0)
    assert [row["kind"] for row in rows] == ["interrupt_required"]


def test_sdk_collects_boolean_answer_from_connector_handler() -> None:
    from maivn._internal.compat.interrupts import typed_interrupt_answer

    tables.put_interrupt(
        "s1", interrupt_id="local", prompt="Approve?", input_type="boolean", choices=None
    )
    tables.write_interrupt_response("s1", "local", "yes")
    handler = interrupts.make_anvil_interrupt_handler(
        "s1", interrupt_id="local", poll_seconds=0.01, timeout_seconds=0.1
    )
    assert typed_interrupt_answer(handler("Approve?"), "boolean") is True


@pytest.mark.parametrize(
    ("input_type", "choices", "bad", "good", "expected"),
    [
        ("boolean", None, "maybe", "no", False),
        ("choice", ["east", "west"], "north", "west", "west"),
    ],
)
def test_local_handler_keeps_typed_answer_and_choice_validation(
    monkeypatch, input_type, choices, bad, good, expected
):
    registry.register_agent("demo", _ApprovalScope(), interrupt_mode="local")
    sessions.bind_owner("s1", "secret-A", agent_key="demo")
    read_response = tables.read_interrupt_response

    def answer(session_id, interrupt_id):
        pending = tables.read_session(session_id).get("interrupts", {})
        assert interrupt_id in pending
        with pytest.raises(ValueError):
            interrupts.submit_interrupt(
                session_id=session_id,
                session_secret="secret-A",
                interrupt_id=interrupt_id,
                response=bad,
            )
        interrupts.submit_interrupt(
            session_id=session_id,
            session_secret="secret-A",
            interrupt_id=interrupt_id,
            response=good,
        )
        return read_response(session_id, interrupt_id)

    monkeypatch.setattr(tables, "read_interrupt_response", answer)
    handler = interrupts.make_anvil_interrupt_handler(
        "s1", input_type=input_type, choices=choices, poll_seconds=0
    )
    assert handler("Choose") == expected
    assert not tables.read_session("s1").get("interrupts")


def test_wait_for_local_interrupt_aborts_when_session_is_cancelled():
    sessions.bind_owner("s1", "secret-A")
    tables.update_session("s1", status="cancelled")
    with pytest.raises(RuntimeError, match="cancelled"):
        interrupts._wait_for_interrupt_response("s1", "local", poll_seconds=0, timeout_seconds=0)


@pytest.mark.parametrize("local", [False, True])
def test_rejects_nested_invalid_answers_before_delivery(local):
    client = _InterruptClient()
    registry.register_agent("demo", _ApprovalScope(), interrupt_client=client)
    sessions.bind_owner("s1", "secret-A", agent_key="demo")
    schema = {
        "type": "object",
        "required": ["records"],
        "additionalProperties": False,
        "properties": {
            "records": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "required": ["count"],
                    "properties": {"count": {"type": "integer", "maximum": 3}},
                },
            }
        },
    }
    tables.record_interrupt("s1", "checkpoint", "tool_argument", "thread", response_schema=schema)
    if local:
        tables.put_interrupt(
            "s1", interrupt_id="checkpoint", prompt="?", input_type="object", choices=None
        )

    def submit(answer):
        interrupts.submit_interrupt(
            session_id="s1", session_secret="secret-A", interrupt_id="checkpoint", response=answer
        )

    for answer, reason in (
        ('{"records": [{"count": "2"}]}', "must be of type integer"),
        ('{"records": [{"count": 8}]}', "must be at most 3"),
        ('{"records": [{}]}', "missing required field 'count'"),
        ('{"records": []}', "must contain at least 1 items"),
        ('{"records": [{"count": 2}], "extra": true}', "contains a field that was not requested"),
    ):
        with pytest.raises(interrupts.InvalidInterruptAnswer, match=reason):
            submit(answer)
        assert "checkpoint" in tables.read_session("s1")["interrupts"]
        assert tables.read_interrupt_response("s1", "checkpoint") is None
        assert client.calls == []

    submit('{"records": [{"count": 2}]}')
    expected = {"records": [{"count": 2}]}
    if local:
        assert tables.read_interrupt_response("s1", "checkpoint") == expected
    else:
        assert client.calls[0][2] == expected
