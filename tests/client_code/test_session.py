from __future__ import annotations

from typing import Any

from maivn_anvil_connector.session import MaivnSession


class _FakeServer:
    def __init__(self, batches: list[list[dict[str, Any]]]) -> None:
        self._batches = batches
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def call(self, fn: str, **kwargs: Any) -> Any:
        self.calls.append((fn, kwargs))
        if fn == "maivn_start_session":
            return {"session_id": "sid-1", "session_secret": "secret-1"}
        if fn == "maivn_drain_events":
            return self._batches.pop(0) if self._batches else []
        return None


def test_session_dispatches_events_and_finishes() -> None:
    server = _FakeServer(
        [
            [{"seq": 1, "kind": "assistant_chunk", "payload": {"data": {"text": "Hi"}}}],
            [{"seq": 2, "kind": "final", "payload": {"data": {"response": "Hi there"}}}],
        ]
    )
    seen: list[str] = []
    s = MaivnSession(agent_key="demo", call=server.call)
    s.on("assistant_chunk", lambda e: seen.append(e.text))
    s.on("final", lambda e: seen.append(f"FINAL:{e.text}"))
    s.start(messages=[{"role": "user", "content": "hi"}])

    s.pump_once()
    s.pump_once()

    assert seen == ["Hi", "FINAL:Hi there"]
    assert s.is_done is True


def test_session_tracks_cursor_high_water_mark() -> None:
    server = _FakeServer(
        [[{"seq": 5, "kind": "status_message", "payload": {"data": {"text": "x"}}}]]
    )
    s = MaivnSession(agent_key="demo", call=server.call)
    s.start(messages=[])
    s.pump_once()
    assert s.cursor == 5
    s.pump_once()
    assert (
        "maivn_drain_events",
        {"session_id": "sid-1", "session_secret": "secret-1", "after_seq": 5},
    ) in server.calls


def test_replay_skipped_and_wildcard_receives_events() -> None:
    row = {"seq": 1, "kind": "status_message", "payload": {"data": {"text": "x"}}}
    server = _FakeServer([[row, row], [row]])
    s = MaivnSession("demo", server.call)
    seen: list[str] = []
    s.on("*", lambda event: seen.append(event.kind))
    s.start([])
    s.pump_once()
    s.pump_once()
    assert seen == ["status_message"]


def test_continuation_preserves_cursor_and_resets_done() -> None:
    server = _FakeServer([[{"seq": 4, "kind": "final", "payload": {"data": {}}}]])
    s = MaivnSession("demo", server.call)
    s.start([])
    s.pump_once()
    s.start([])
    assert not s.is_done
    assert s.cursor == 4
    assert server.calls[-1][1]["session_id"] == "sid-1"
    assert server.calls[-1][1]["session_secret"] == "secret-1"


def test_terminal_events_and_new_session_reset_cursor() -> None:
    class Server(_FakeServer):
        def call(self, fn: str, **kwargs: Any) -> Any:
            if fn == "maivn_start_session" and self.calls:
                return {"session_id": "sid-2", "session_secret": "secret-2"}
            return super().call(fn, **kwargs)

    for kind in ("session_end", "cancelled"):
        server = Server([[{"seq": 7, "kind": kind, "payload": {"data": {}}}]])
        s = MaivnSession("demo", server.call)
        s.start([])
        s.pump_once()
        assert s.is_done
        s.start([])
        assert not s.is_done
        assert s.cursor == 0


def test_restart_after_cancel_requests_fresh_session() -> None:
    server = _FakeServer(
        [[{"seq": 5, "kind": "assistant_chunk", "payload": {"data": {"text": "Hi"}}}]]
    )
    session = MaivnSession("demo", server.call)
    session.start([])
    session.pump_once()
    session.cancel()
    session.start([{"role": "user", "content": "Try again"}])
    assert "session_id" not in server.calls[-1][1]
    assert "session_secret" not in server.calls[-1][1]
    assert session.cursor == 0
    assert not session.is_done


def test_late_drain_after_cancel_is_ignored() -> None:
    def call(fn, **kwargs):
        if fn == "maivn_start_session":
            return {"session_id": "sid-1", "session_secret": "secret-1"}
        if fn == "maivn_drain_events":
            session.cancel()
            return [{"seq": 1, "kind": "final", "payload": {"data": {"response": "stale"}}}]
        return None

    session = MaivnSession("demo", call)
    events = []
    session.on("*", events.append)
    session.start([])
    session.pump_once()

    assert not events
    assert session.cursor == 0


def test_subscribers_can_use_original_sdk_event_type_or_chat_alias() -> None:
    server = _FakeServer(
        [
            [
                {
                    "seq": 1,
                    "kind": "assistant_chunk",
                    "payload": {
                        "data": {"text": "Hi"},
                        "source": {"type": "status_message_chunk"},
                    },
                }
            ]
        ]
    )
    session = MaivnSession("demo", server.call)
    seen: list[str] = []
    for kind in ("assistant_chunk", "*"):
        session.on(kind, lambda event, subscribed=kind: seen.append(subscribed))
    session.on_source("status_message_chunk", lambda event: seen.append("status_message_chunk"))
    session.start([])
    session.pump_once()
    assert seen == ["assistant_chunk", "status_message_chunk", "*"]


def test_recovery_cannot_replace_a_new_turn():
    def call(fn, **kwargs):
        if fn == "maivn_start_session":
            return {"session_id": "new", "session_secret": "secret"}
        assert fn == "maivn_cancel_session"
        session.detach()
        session.start([])
        stale = {"seq": 1, "kind": "final", "payload": {"data": {"response": "old"}}}
        return {"finished": True, "rows": [stale]}

    session = MaivnSession("demo", call)
    events = []
    session.on("*", events.append)
    session.start([])
    session.recover_or_cancel()
    assert not events and not session.is_done and session.cursor == 0
    assert session.session_id == "new"


def test_child_terminal_source_does_not_finish_root_transcript():
    server = _FakeServer(
        [
            [
                {
                    "seq": 1,
                    "kind": "agent_final",
                    "payload": {"data": {}, "source": {"type": "final", "is_root": False}},
                },
                {
                    "seq": 2,
                    "kind": "agent_error",
                    "payload": {"data": {}, "source": {"type": "error", "is_root": False}},
                },
            ]
        ]
    )
    session = MaivnSession("demo", server.call)
    root = []
    child = []
    session.on("final", root.append)
    session.on("error", root.append)
    session.on_source("final", child.append)
    session.on_source("error", child.append)
    session.start([])
    session.pump_once()
    assert not root and not session.is_done
    assert [event.kind for event in child] == ["agent_final", "agent_error"]
