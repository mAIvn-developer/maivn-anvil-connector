from __future__ import annotations

import threading

import pytest
from maivn import ApprovalDecision
from maivn_anvil_connector import interrupts, tables


class _ApprovalScope:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, ApprovalDecision]] = []

    def submit_approval(
        self, thread_id: str, interrupt_id: str, *, decision: ApprovalDecision
    ) -> dict[str, str]:
        self.calls.append((thread_id, interrupt_id, decision))
        return {"thread_id": thread_id, "interrupt_id": interrupt_id}


def test_handler_resolves_active_session_when_unset() -> None:
    scope = _ApprovalScope()
    token = interrupts.set_active_session("s-active", scope=scope)
    try:
        tables.put_interrupt(
            "s-active", interrupt_id="i1", prompt="?", input_type="text", choices=None
        )
        handler = interrupts.make_anvil_interrupt_handler(interrupt_id="i1", poll_seconds=0)
        tables.write_interrupt_response("s-active", "i1", "yes")
        assert handler("?") == "yes"
        assert scope.calls == []
    finally:
        interrupts.reset_active_session(token)


def test_handler_falls_back_to_thread_local_session() -> None:
    """Active session binding works on a worker thread (Anvil background-task path)."""
    results: list[str] = []
    scopes: list[_ApprovalScope] = []
    ready = threading.Event()
    release = threading.Event()

    def worker() -> None:
        scope = _ApprovalScope()
        scopes.append(scope)
        token = interrupts.set_active_session("s-thread", scope=scope)
        try:
            tables.put_interrupt(
                "s-thread", interrupt_id="i3", prompt="?", input_type="text", choices=None
            )
            handler = interrupts.make_anvil_interrupt_handler(interrupt_id="i3", poll_seconds=0)
            ready.set()
            release.wait(timeout=2.0)
            results.append(handler("?"))
        finally:
            interrupts.reset_active_session(token)

    thread = threading.Thread(target=worker)
    thread.start()
    assert ready.wait(timeout=2.0)
    tables.write_interrupt_response("s-thread", "i3", "yes")
    release.set()
    thread.join(timeout=2.0)
    assert results == ["yes"]
    assert scopes[0].calls == []


def test_handler_without_session_raises() -> None:
    handler = interrupts.make_anvil_interrupt_handler(interrupt_id="i2", poll_seconds=0)
    with pytest.raises(RuntimeError):
        handler("?")
