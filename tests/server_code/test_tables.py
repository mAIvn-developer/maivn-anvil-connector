from __future__ import annotations

from datetime import UTC

from maivn_anvil_connector import tables


def test_first_stream_update_needs_no_history_query(monkeypatch):
    def unexpected_lookup(session_id):
        raise AssertionError("A new session has no history to scan")

    monkeypatch.setattr(tables, "next_event_seq", unexpected_lookup)
    tables.claim_session("new", new_owner="owner", agent_key="support", run_id="run")
    assert tables.append_next_event("new", kind="chunk", payload={}, run_id="run") == 1
    tables.finish_session("new", "complete", events=[("final", {})], run_id="run")
    assert [r["seq"] for r in tables.read_events("new", after_seq=0)] == [1, 2]


def test_append_event_assigns_increasing_seq() -> None:
    tables.append_event("s1", seq=1, kind="status_message", payload={"text": "hi"})
    tables.append_event("s1", seq=2, kind="final", payload={"response": "done"})
    rows = tables.read_events("s1", after_seq=0)
    assert [r["seq"] for r in rows] == [1, 2]


def test_read_events_respects_cursor() -> None:
    tables.append_event("s1", seq=1, kind="a", payload={})
    tables.append_event("s1", seq=2, kind="b", payload={})
    rows = tables.read_events("s1", after_seq=1)
    assert [r["kind"] for r in rows] == ["b"]


def test_sequence_bootstrap_handles_anvil_iterator_slices(monkeypatch):
    table = tables.app_tables.maivn_events
    search = table.search

    class Results:
        def __init__(self, rows):
            self.rows = rows

        def __getitem__(self, page):
            assert page == slice(None, 1)
            return iter(self.rows[page])

    def ordered(*args, **filters):
        rows = search(*args, **filters)
        return Results(rows) if args else rows

    monkeypatch.setattr(table, "search", ordered)
    assert tables.next_event_seq("empty") == 1
    tables.bind_session_owner("s1", "owner")
    assert tables.append_next_event("s1", kind="assistant_chunk", payload={}) == 1
    tables.bind_session_owner("legacy", "owner")
    tables.append_event("legacy", seq=42, kind="status_message", payload={})
    assert tables.finish_session("legacy", "failed", events=[("error", {})])
    terminal = table.get(session_id="legacy", kind="error")
    assert terminal is not None and terminal["seq"] == 43


def test_events_scoped_by_session() -> None:
    tables.append_event("s1", seq=1, kind="a", payload={})
    tables.append_event("s2", seq=1, kind="b", payload={})
    assert [r["kind"] for r in tables.read_events("s2", after_seq=0)] == ["b"]


def test_replaced_worker_cannot_append_or_publish_to_a_newer_turn():
    tables.bind_session_owner("s1", "owner")
    tables.claim_session("s1", run_id="old")
    tables.finish_session("s1", "failed", run_id="old")
    tables.claim_session("s1", run_id="new")
    assert not tables.bind_sdk_session("s1", "sdk-old", run_id="old")
    assert tables.append_next_event("s1", kind="chunk", payload={}, run_id="old") is None
    assert not tables.finish_session("s1", "complete", events=[("final", {})], run_id="old")
    assert not tables.read_events("s1", after_seq=0)
    assert tables.read_session("s1")["status"] == "running"


def test_session_owner_round_trip() -> None:
    tables.bind_session_owner("s1", "owner-A")
    assert tables.read_session_owner("s1") == "owner-A"
    tables.bind_session_owner("s1", "owner-B")
    assert tables.read_session_owner("s1") == "owner-B"


def test_session_owner_row_is_not_drained_to_client() -> None:
    tables.bind_session_owner("s1", "owner-A")
    tables.append_event("s1", seq=1, kind="final", payload={"data": {"response": "done"}})
    rows = tables.read_events("s1", after_seq=0)
    assert [r["kind"] for r in rows] == ["final"]


def test_cancel_clears_pending_interrupts_without_affecting_other_sessions() -> None:
    for sid in ("cancelled", "other"):
        tables.bind_session_owner(sid, "owner", agent_key="agent")
        tables.record_interrupt(sid, "approval", "tool_approval", "thread")
        tables.put_interrupt(
            sid, interrupt_id="approval", prompt="Approve?", input_type="boolean", choices=None
        )
    tables.cancel_session("cancelled")
    assert not tables.read_session("cancelled").get("interrupts")
    assert not tables.interrupt_exists("cancelled", "approval")
    assert tables.interrupt_exists("other", "approval")
    assert "approval" in tables.read_session("other")["interrupts"]

    tables.bind_session_owner("fresh", "owner", agent_key="agent")
    tables.record_interrupt("fresh", "next", "tool_approval", "thread")
    tables.put_interrupt(
        "fresh", interrupt_id="next", prompt="Approve?", input_type="boolean", choices=None
    )
    assert list(tables.read_session("fresh")["interrupts"]) == ["next"]
    assert tables.interrupt_exists("fresh", "next")


def test_cancelled_session_rejects_late_interrupt_writes() -> None:
    tables.bind_session_owner("cancelled", "owner", agent_key="agent")
    tables.cancel_session("cancelled")
    tables.record_interrupt("cancelled", "late", "tool_approval", "thread")
    tables.put_interrupt(
        "cancelled", interrupt_id="late", prompt="Approve?", input_type="boolean", choices=None
    )
    assert not tables.read_session("cancelled").get("interrupts")
    assert not tables.interrupt_exists("cancelled", "late")

    tables.put_interrupt(
        "legacy", interrupt_id="still-valid", prompt="?", input_type="text", choices=None
    )
    assert tables.interrupt_exists("legacy", "still-valid")


def test_cursor_is_sorted_and_bounded_but_late_downloads_are_still_visible():
    from maivn_anvil_connector import session_files

    tables.bind_session_owner("sid", "private")
    tables.append_event(
        "sid",
        seq=506,
        kind="artifact.available",
        payload={"data": {"artifact_id": "file", "revision": 3}},
    )
    for seq in range(505, 0, -1):
        tables.append_event("sid", seq=seq, kind="chunk", payload={})
    page = tables.read_events("sid", after_seq=-1, limit=10000)
    assert [r["seq"] for r in page] == list(range(1, 501))
    assert len(tables.read_events("sid", after_seq=500)) == 6
    assert session_files._announced("sid", "file", 3)


def test_showcase_cleanup_preserves_recent_sessions_and_active_approvals(monkeypatch):
    from datetime import datetime, timedelta

    import anvil.server

    monkeypatch.delenv("MAIVN_ANVIL_LOCAL_SHOWCASE", raising=False)
    old = datetime.now(UTC) - timedelta(hours=25)
    for sid in ("old", "stopped", "fresh", "live", "lost"):
        tables.bind_session_owner(sid, "credential")
        tables.append_next_event(sid, kind="chunk", payload={})
        tables.put_interrupt(sid, interrupt_id="q", prompt="?", input_type="text", choices=None)
        if sid in ("live", "lost"):
            task = anvil.server.launch_background_task("run_agent_session")
            if sid == "lost":
                task.kill()
            tables.update_session(sid, status="running", task_id=task.get_id(), last_activity=0)
        else:
            tables.update_session(sid, status="cancelled" if sid == "stopped" else "complete")
        if sid != "fresh":
            row = tables._owner_row(sid)
            assert row is not None
            row["created"] = old
            row["payload"] = {**row["payload"], "last_activity": 0}
    tables.expire_showcase_history()
    assert tables.read_session("old")
    monkeypatch.setenv("MAIVN_ANVIL_LOCAL_SHOWCASE", "1")
    tables.expire_showcase_history()
    for sid in ("old", "stopped", "lost"):
        assert not tables.read_session(sid) and not tables.read_events(sid, after_seq=0)
        assert not tables.interrupt_exists(sid, "q")
    for sid in ("live", "fresh"):
        assert tables.read_session(sid) and tables.interrupt_exists(sid, "q")
