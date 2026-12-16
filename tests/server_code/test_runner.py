from __future__ import annotations

from typing import Any

import pytest
from maivn import StreamEvent
from maivn_anvil_connector import drain, registry, runner, sessions, tables


def _stream_event(position: int, kind: str, payload: dict[str, Any]) -> StreamEvent:
    return StreamEvent(
        position=position,
        event_type=kind,
        data={
            "event_id": f"evt-{position}",
            "ordinal": f"ord-{position}",
            "type": kind,
            "session_id": "s1",
            "root_event_id": "evt-root",
            "trigger_chain_depth": 0,
            "job_depth": 0,
            "job_index": 0,
            "actor": "agent:demo",
            "mode": "hosted",
            "payload": payload,
            "ts": "2026-07-04T12:00:00Z",
        },
    )


class _StubAgent:
    name = "demo"

    def __init__(self, events: list[Any]) -> None:
        self._events = events
        self.last_messages: Any = None
        self.last_options: Any = None
        self.last_thread_id: str | None = None

    def stream(self, messages: Any, **kwargs: Any) -> list[Any]:
        self.last_messages = messages
        self.last_options = kwargs.get("options")
        return self._events


def test_runner_writes_final_event() -> None:
    agent = _StubAgent([_stream_event(1, "final", {"response": "hi"})])
    registry.reset()
    registry.register_agent("demo", agent)
    runner.run_agent_session(
        session_id="s1", agent_key="demo", messages=[{"role": "user", "content": "hi"}]
    )
    rows = tables.read_events("s1", after_seq=0)
    assert any(r["kind"] == "final" for r in rows)
    assert agent.last_options.thread_id == "s1"
    assert agent.last_options.stream_deltas is True


def test_runner_forwards_a_valid_file_announcement_without_internal_ids():
    event = _stream_event(
        1,
        "artifact.available",
        {
            "event_type": "artifact.available",
            "artifact_state": "available",
            "artifact_id": "fixture",
            "logical_output_id": "internal-output-id",
            "custody": "ordinary",
            "revision": 1,
        },
    )
    agent = _StubAgent([event, _stream_event(2, "final", {"response": "Ready"})])
    registry.register_agent("file", agent)
    runner.run_agent_session(session_id="files", agent_key="file", messages=[])
    rows = tables.read_events("files", after_seq=0)
    assert [row["kind"] for row in rows] == ["artifact.available", "final"]
    assert rows[0]["payload"]["data"]["artifact_id"] == "fixture"
    assert "internal-output-id" not in repr(rows)


def test_runner_writes_error_event_on_failure(capsys) -> None:
    registry.reset()

    class _Boom:
        name = "boom"

        def stream(self, messages: Any, **kwargs: Any) -> list[Any]:
            raise RuntimeError("upstream down")

    registry.register_agent("boom", _Boom())
    runner.run_agent_session(session_id="s2", agent_key="boom", messages=[])
    rows = tables.read_events("s2", after_seq=0)
    assert any(r["kind"] == "error" for r in rows)
    # The internal failure detail is never persisted.
    assert all("upstream down" not in str(r["payload"]) for r in rows)
    log = capsys.readouterr().out
    assert "upstream down" not in log
    assert "s2" in log and "RuntimeError" in log


def test_runner_without_the_sdk_still_ends_the_run_with_an_error(monkeypatch) -> None:
    import sys

    registry.reset()
    registry.register_agent("demo", _StubAgent([]))
    monkeypatch.setitem(sys.modules, "maivn", None)  # importing it now raises ImportError
    runner.run_agent_session(session_id="s-nosdk", agent_key="demo", messages=[])
    rows = tables.read_events("s-nosdk", after_seq=0)
    errors = [r for r in rows if r["kind"] == "error"]
    assert errors and errors[0]["payload"]["data"]["code"] == "sdk_missing"


def test_partial_write_failure_still_publishes_one_safe_terminal(monkeypatch, capsys):
    original = tables.append_next_event

    def flaky(session_id, **kwargs):
        if kwargs["payload"]["data"].get("text") == "tail":
            raise RuntimeError("private database message")
        return original(session_id, **kwargs)

    class BrokenStream:
        def stream(self, messages, **kwargs):
            yield _stream_event(1, "status_message_chunk", {"content_delta": "first"})
            yield _stream_event(2, "status_message_chunk", {"content_delta": "tail"})
            raise RuntimeError("private stream message")

    monkeypatch.setattr(tables, "append_next_event", flaky)
    registry.register_agent("broken", BrokenStream())
    runner.run_agent_session(session_id="test", agent_key="broken", messages=[])
    rows = tables.read_events("test", after_seq=0)
    assert [r["kind"] for r in rows] == ["assistant_chunk", "error"]
    assert "private" not in capsys.readouterr().out + str(rows)


def test_runner_uses_public_stream_and_preserves_existing_sequence() -> None:
    class Agent:
        name = "agent"

        def stream(self, messages, **kwargs):
            self.messages, self.kwargs = messages, kwargs
            return [_stream_event(1, "final", {"response": "ok"})]

    agent = Agent()
    registry.register_agent("stream-test", agent)
    tables.append_event("stream-sid", seq=4, kind="final", payload={})
    runner.run_agent_session(
        session_id="stream-sid",
        agent_key="stream-test",
        messages=[{"role": "user", "content": "hi"}],
    )
    assert agent.kwargs["stream_response"] is True
    assert agent.kwargs["options"].thread_id == "stream-sid"
    assert agent.kwargs["options"].stream_deltas is True
    assert tables.read_events("stream-sid", after_seq=4)[0]["kind"] == "final"


def test_terminal_publication_allows_immediate_followup(monkeypatch) -> None:
    class Agent:
        def stream(self, messages, **kwargs):
            yield _stream_event(1, "status_message_chunk", {"content_delta": "first"})
            yield _stream_event(2, "final", {"response": "first"})
            yield _stream_event(3, "status_message", {"message": "finished"})

    registry.register_agent("demo", Agent())
    result = sessions.start_session(agent_key="demo", messages=[])
    observed = []
    append = tables.append_event

    def observe(session_id, *, seq, kind, payload):
        if kind == "final":
            observed.append(tables.read_session(session_id)["status"])
        return append(session_id, seq=seq, kind=kind, payload=payload)

    monkeypatch.setattr(tables, "append_event", observe)
    runner.run_agent_session(session_id=result["session_id"], agent_key="demo", messages=[])

    rows = drain.drain_events(**result, after_seq=0)
    assert observed == ["complete"]
    assert [row["kind"] for row in rows] == ["assistant_chunk", "final", "status_message"]
    assert sessions.start_session(agent_key="demo", messages=[], **result) == result


def test_records_canonical_checkpoint_metadata() -> None:
    registry.register_agent("demo", _StubAgent([]))
    tables.bind_session_owner("s1", "secret", agent_key="demo")
    event = _stream_event(
        2,
        "interrupt_required",
        {
            "interrupt": {
                "checkpoint_id": "check-1",
                "thread_id": "thread-1",
                "kind": "tool_argument",
                "question": "Name?",
                "response_schema": {"type": "string"},
            }
        },
    ).event
    runner._record_event("s1", event)
    pending = tables.read_session("s1")["interrupts"]["check-1"]
    assert pending["thread_id"] == "thread-1"
    assert pending["kind"] == "tool_argument"
    assert pending["response_schema"] == {"type": "string"}


def test_remote_approval_is_still_published_for_a_local_argument_handler() -> None:
    agent = _StubAgent(
        [
            _stream_event(
                1,
                "interrupt_required",
                {
                    "interrupt": {
                        "checkpoint_id": "approval",
                        "thread_id": "thread-1",
                        "kind": "tool_approval",
                        "question": "Approve?",
                        "response_schema": {"type": "boolean"},
                    }
                },
            ),
            _stream_event(2, "final", {"response": "done"}),
        ]
    )
    registry.register_agent("demo", agent, interrupt_mode="local")
    result = sessions.start_session(agent_key="demo", messages=[])
    runner.run_agent_session(session_id=result["session_id"], agent_key="demo", messages=[])
    rows = drain.drain_events(**result, after_seq=0)
    assert rows[0]["kind"] == "interrupt_required"
    assert rows[0]["payload"]["data"]["interrupt_id"] == "approval"


def test_local_interrupt_and_customer_tool_keep_anvils_native_context(monkeypatch):
    import contextvars
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from maivn_anvil_connector import gateway, interrupts

    owner = threading.get_ident()
    operations = []

    def sdk_thread(function, *args):
        context = contextvars.copy_context()
        with ThreadPoolExecutor(max_workers=1) as executor:
            return executor.submit(context.run, function, *args).result(timeout=2)

    for name in (
        "read_session",
        "record_interrupt",
        "put_interrupt",
        "append_next_event",
        "clear_interrupt",
        "clear_remote_interrupt",
    ):
        original = getattr(tables, name)

        def guarded(*args, _original=original, _name=name, **kwargs):
            assert threading.get_ident() == owner, "Call from invalid context"
            operations.append(_name)
            return _original(*args, **kwargs)

        monkeypatch.setattr(tables, name, guarded)

    def response(session_id, interrupt_id):
        assert threading.get_ident() == owner, "Call from invalid context"
        rows = tables.read_events(session_id, after_seq=0)
        assert sum(row["kind"] == "interrupt_required" for row in rows) == 1
        return False

    monkeypatch.setattr(tables, "read_interrupt_response", response)
    handler = interrupts.make_anvil_interrupt_handler(input_type="boolean", poll_seconds=0)

    @gateway.on_anvil_server
    def native_tool():
        assert threading.get_ident() == owner, "Call from invalid context"
        return "native result"

    class Agent:
        name = "native-context"
        answer = None

        def stream(self, messages, **options):
            yield _stream_event(
                1,
                "interrupt_required",
                {
                    "interrupt": {
                        "checkpoint_id": "canonical",
                        "thread_id": "s1",
                        "kind": "tool_argument",
                        "question": "Approve?",
                        "response_schema": {"type": "boolean"},
                    }
                },
            )
            self.answer = sdk_thread(handler, "Approve?")
            result = sdk_thread(native_tool)
            yield _stream_event(2, "final", {"response": result})

    agent = Agent()
    registry.register_agent("native-context", agent, interrupt_mode="local")
    tables.bind_session_owner("s1", "secret", agent_key="native-context")
    runner.run_agent_session(session_id="s1", agent_key="native-context", messages=[])
    rows = tables.read_events("s1", after_seq=0)
    assert [row["kind"] for row in rows] == ["interrupt_required", "final"]
    assert agent.answer is False
    assert operations.count("record_interrupt") == 1
    assert not list(tables.app_tables.maivn_io.search(session_id="s1"))


def test_a_finished_demo_run_adds_its_tokens_to_the_day(monkeypatch) -> None:
    from maivn_anvil_connector import limits

    usage = {"input_tokens": 5000, "output_tokens": 700, "total_tokens": 5700}
    agent = _StubAgent([_stream_event(1, "final", {"response": "hi", "token_usage": usage})])
    registry.reset()
    registry.register_agent("ask_maivn_docs", agent)
    recorded = []
    monkeypatch.setattr(limits, "_add_showcase_tokens", recorded.append)
    monkeypatch.setenv("MAIVN_ANVIL_LOCAL_SHOWCASE", "1")
    runner.run_agent_session(session_id="s-tally", agent_key="ask_maivn_docs", messages=[])
    assert recorded == [5700]
    assert agent.last_options.max_expense_usd is None  # No dollar ceiling on demo runs.
    monkeypatch.delenv("MAIVN_ANVIL_LOCAL_SHOWCASE")
    runner.run_agent_session(session_id="s-host", agent_key="ask_maivn_docs", messages=[])
    assert recorded == [5700]  # A customer app's runs are never counted.


def test_an_app_can_cap_every_run_of_an_agent(monkeypatch) -> None:
    import pytest

    monkeypatch.delenv("MAIVN_ANVIL_LOCAL_SHOWCASE", raising=False)
    agent = _StubAgent([_stream_event(1, "final", {"response": "hi"})])
    registry.reset()
    registry.register_agent("support", agent, max_expense_usd="0.25")
    runner.run_agent_session(session_id="s-own", agent_key="support", messages=[])
    assert agent.last_options.max_expense_usd == "0.25"
    with pytest.raises(ValueError):
        registry.register_agent("bad", agent, max_expense_usd="free")
    with pytest.raises(ValueError):
        registry.register_agent("bad", agent, max_expense_usd="0")


def test_an_agent_registered_with_a_ceiling_keeps_it_on_the_demo_site(monkeypatch) -> None:
    agent = _StubAgent([_stream_event(1, "final", {"response": "hi"})])
    registry.reset()
    monkeypatch.setenv("MAIVN_ANVIL_LOCAL_SHOWCASE", "1")
    registry.register_agent("ask_maivn_docs", agent, max_expense_usd="0.50")
    runner.run_agent_session(session_id="s-own", agent_key="ask_maivn_docs", messages=[])
    assert agent.last_options.max_expense_usd == "0.50"


def test_a_demo_run_without_counts_asks_the_platform(monkeypatch) -> None:
    from types import SimpleNamespace

    from maivn_anvil_connector import gateway, limits

    agent = _StubAgent([_stream_event(1, "final", {"response": "hi"})])
    registry.reset()
    registry.register_agent("ask_maivn_docs", agent)
    recorded = []
    monkeypatch.setattr(limits, "_add_showcase_tokens", recorded.append)
    monkeypatch.setenv("MAIVN_ANVIL_LOCAL_SHOWCASE", "1")
    asked = []

    class Client:
        def session_usage(self, sdk_session_id):
            asked.append(sdk_session_id)
            settled = len(asked) > 1  # Still filling in on the first read.
            return SimpleNamespace(
                settled=settled,
                input_tokens=200 if settled else 20,
                output_tokens=380,
                cache_read_input_tokens=4000 if settled else 0,
                cache_creation_input_tokens=0,
            )

    monkeypatch.setattr(gateway, "get_client", lambda: Client())
    monkeypatch.setattr(runner, "_USAGE_SETTLE_WAIT", 0)
    tables.bind_session_owner("s1", "owner", agent_key="ask_maivn_docs")
    runner.run_agent_session(session_id="s1", agent_key="ask_maivn_docs", messages=[])
    assert asked == ["s1", "s1"] and recorded == [4580]


def test_first_text_and_a_quiet_tail_are_saved_before_the_next_event(monkeypatch):
    import threading

    first, tail = threading.Event(), threading.Event()
    saved = []
    owner = threading.get_ident()
    append = tables.append_event

    def save(session_id, *, seq, kind, payload):
        assert threading.get_ident() == owner
        append(session_id, seq=seq, kind=kind, payload=payload)
        if kind == "assistant_chunk":
            saved.append(payload["data"]["text"])
            (first if len(saved) == 1 else tail).set()

    class Agent:
        def stream(self, messages, **kwargs):
            yield _stream_event(1, "status_message", {"message": "Working"})
            yield _stream_event(2, "status_message_chunk", {"content_delta": "first"})
            assert first.wait(2)
            yield _stream_event(3, "status_message_chunk", {"content_delta": " tail"})
            # The worker is now silent. Only the queue deadline can wake the writer.
            assert tail.wait(2)
            yield _stream_event(4, "final", {"response": "first tail"})

    monkeypatch.setattr(tables, "append_event", save)
    registry.register_agent("quiet", Agent())
    runner.run_agent_session(session_id="quiet", agent_key="quiet", messages=[])
    assert saved == ["first", " tail"]
    assert tables.read_events("quiet", after_seq=3)[0]["kind"] == "final"


def test_long_stream_reads_one_owner_per_update_and_one_on_an_empty_poll(monkeypatch):
    from itertools import count
    from types import SimpleNamespace

    import anvil.server
    from maivn_anvil_connector import events_writer

    ticks = count()
    monkeypatch.setattr(
        events_writer, "time", SimpleNamespace(monotonic=lambda: next(ticks) * 0.12)
    )
    packets = [
        _stream_event(i, "status_message_chunk", {"content_delta": "a"}) for i in range(1, 201)
    ]
    packets.append(_stream_event(201, "final", {"response": "a" * 200}))
    registry.register_agent("count", _StubAgent(packets))
    owner = sessions.start_session(agent_key="count", messages=[])
    sid = owner["session_id"]
    # A long earlier turn, including a legacy owner without a counter.
    tables.update_session(sid, event_seq=None)
    for i in range(1, 701):
        tables.append_event(sid, seq=i, kind="status_message", payload={})
    visits = []
    table = tables.app_tables.maivn_events
    search = table.search

    def counted(*args, **filters):
        rows = search(*args, **filters)
        if filters == {"session_id": sid}:
            assert args and args[0]["ascending"] is False
            visits.append("legacy")
        else:
            visits.append(len(rows))
        return rows

    monkeypatch.setattr(table, "search", counted)
    runner.run_agent_session(**anvil.server._background[0][2])
    assert visits.count("legacy") == 1
    assert visits.count(1) <= 204 and len(visits) <= 205
    visits.clear()
    assert drain.drain_events(**owner, after_seq=901) == []
    assert visits == [1, 0]
    assert [r["seq"] for r in drain.drain_events(**owner, after_seq=899)] == [900, 901]
    assert tables.read_session(sid)["event_seq"] == 901


def test_stop_during_cold_setup_skips_paid_invocation(monkeypatch):
    import anvil.server

    agent = _StubAgent([])
    registry.register_agent("cold", agent)
    owner = sessions.start_session(agent_key="cold", messages=[])
    task = anvil.server._background[0][2]
    stopped = []

    def prepare(messages):
        stopped.append(sessions.cancel_session(**owner))
        return []

    monkeypatch.setattr(runner, "to_sdk_messages", prepare)
    runner.run_agent_session(**task)
    assert agent.last_messages is None
    assert stopped == [{"remote_cancelled": True}]
    assert tables.read_session(owner["session_id"])["status"] == "cancelled"


def test_stop_before_the_sdk_id_arrives_cancels_that_run(monkeypatch):
    import anvil.server

    remote = []

    class Agent:
        def stream(self, messages, **kwargs):
            return [_stream_event(1, "final", {"response": "late"})]

    registry.register_agent("early", Agent(), cancel=remote.append)
    owner = sessions.start_session(agent_key="early", messages=[])
    original = tables.bind_sdk_session

    def stop_first(*args, **kwargs):
        assert sessions.cancel_session(**owner) == {"remote_cancelled": False}
        return original(*args, **kwargs)

    monkeypatch.setattr(tables, "bind_sdk_session", stop_first)
    runner.run_agent_session(**anvil.server._background[0][2])
    assert remote == ["s1"]
    assert [r["kind"] for r in drain.drain_events(**owner, after_seq=0)] == ["error"]
    assert tables.read_session(owner["session_id"])["status"] == "cancelled"


@pytest.mark.parametrize("outcome", ["confirmed", "finished", "unconfirmed"])
def test_early_stop_checks_usage_once_and_only_releases_confirmed_runs(monkeypatch, outcome):
    import anvil.server
    from maivn_anvil_connector import limits

    monkeypatch.setenv("MAIVN_ANVIL_LOCAL_SHOWCASE", "1")
    checks = []

    class Finished(Exception):
        status_code = 409
        code = "invoke_not_running"

    def cancel(sdk_id):
        assert sdk_id == "s1"
        if outcome == "finished":
            raise Finished()
        return outcome == "confirmed"

    def usage(sdk_id, *, attempts):
        checks.append((sdk_id, attempts))
        raise RuntimeError("Usage still settling")

    key = "ask_maivn_docs"
    agent = _StubAgent([_stream_event(1, "status_message", {"message": "late"})])
    registry.register_agent(key, agent, cancel=cancel)
    owner = sessions.start_session(agent_key=key, messages=[{"content": "Stop early"}])
    task = anvil.server._background[0][2]
    original = tables.bind_sdk_session

    def stop_first(*args, **kwargs):
        assert sessions.cancel_session(**owner) == {"remote_cancelled": False}
        return original(*args, **kwargs)

    monkeypatch.setattr(tables, "bind_sdk_session", stop_first)
    monkeypatch.setattr(runner, "_platform_usage", usage)
    runner.run_agent_session(**task)
    state = limits._today(task["run_id"])[2]
    assert state["deferred"] == {task["run_id"]: "s1"}
    assert (task["run_id"] in state["active"]) == (outcome == "unconfirmed")
    assert checks == [("s1", 1)]


def test_duplicate_worker_cannot_finish_another_invocation():
    import anvil.server

    registry.register_agent("duplicate", _StubAgent([]))
    owner = sessions.start_session(agent_key="duplicate", messages=[])
    task = anvil.server._background[0][2]
    assert tables.mark_worker_started(owner["session_id"], task["run_id"])
    runner.run_agent_session(**task)
    assert tables.read_session(owner["session_id"])["status"] == "running"
    assert drain.drain_events(**owner, after_seq=0) == []


def test_showcase_tally_uses_original_id_even_after_next_turn_starts(monkeypatch):
    import anvil.server
    from maivn_anvil_connector import limits

    monkeypatch.setenv("MAIVN_ANVIL_LOCAL_SHOWCASE", "1")
    key = "ask_maivn_docs"
    registry.register_agent(key, _StubAgent([_stream_event(1, "final", {"response": "A"})]))
    owner = sessions.start_session(agent_key=key, messages=[{"content": "A"}])
    task = anvil.server._background[0][2]
    asked = []
    finish = tables.finish_session

    def followup(*args, **kwargs):
        assert finish(*args, **kwargs)
        sessions.start_session(**owner, agent_key=key, messages=[{"content": "B"}])
        tables.update_session(owner["session_id"], sdk_session_id="second")
        return True

    def usage(sdk_id, **kw):
        asked.append(sdk_id)
        return {"total_tokens": 23}

    monkeypatch.setattr(tables, "finish_session", followup)
    monkeypatch.setattr(runner, "_platform_usage", usage)
    runner.run_agent_session(**task)
    assert asked == ["s1"]
    runner.maivn_settle_usage(run_id=task["run_id"], agent_key=key, sdk_session_id="s1")
    state = limits._today()[2]
    assert state["tokens"] == 23 and list(state["active"]) == [
        anvil.server._background[1][2]["run_id"]
    ]


def test_cancel_recovery_defers_unsettled_usage_without_sleeping(monkeypatch):
    from types import SimpleNamespace

    import anvil.server
    from maivn_anvil_connector import gateway, limits

    monkeypatch.setenv("MAIVN_ANVIL_LOCAL_SHOWCASE", "1")
    waits = []
    checks = []
    monkeypatch.setattr("time.sleep", waits.append)

    class Client:
        def session_usage(self, sdk_id):
            checks.append(sdk_id)
            return SimpleNamespace(settled=False)

    monkeypatch.setattr(gateway, "get_client", lambda: Client())
    key = "ask_maivn_docs"
    registry.register_agent(key, _StubAgent([]))
    sessions.start_session(agent_key=key, messages=[{"content": "Stopped"}])
    run_id = anvil.server._background[0][2]["run_id"]
    runner.maivn_settle_usage(run_id=run_id, agent_key=key, sdk_session_id="cancelled")
    assert checks == ["cancelled"] and not waits
    state = limits._today()[2]
    assert state["tokens"] == 0 and state["deferred"] == {run_id: "cancelled"}
    assert run_id in state["active"]


def test_unsettled_usage_on_failure_is_rechecked_after_another_run(monkeypatch):
    from types import SimpleNamespace

    import anvil.server
    from maivn_anvil_connector import gateway, limits

    monkeypatch.setenv("MAIVN_ANVIL_LOCAL_SHOWCASE", "1")
    monkeypatch.setattr(runner, "_USAGE_SETTLE_WAIT", 0)
    key = "ask_maivn_docs"
    registry.register_agent(key, _StubAgent([_stream_event(1, "status_message", {"message": "a"})]))
    settled = False

    class Client:
        def session_usage(self, sdk_id):
            assert sdk_id == "s1"
            return SimpleNamespace(settled=settled, input_tokens=15 if settled else 1)

    monkeypatch.setattr(gateway, "get_client", lambda: Client())
    sessions.start_session(agent_key=key, messages=[{"content": "A"}])
    task = anvil.server._background[0][2]
    runner.run_agent_session(**task)
    state = limits._today()[2]
    assert state["tokens"] == 0 and state["deferred"] == {task["run_id"]: "s1"}
    settled = True
    sessions.start_session(agent_key=key, messages=[{"content": "B"}])
    runner._tally_tokens(
        "second",
        key,
        [("final", {"data": {"token_usage": {"total_tokens": 10}}})],
        run_id=anvil.server._background[1][2]["run_id"],
    )
    state = limits._today()[2]
    assert state["tokens"] == 25 and not state["active"] and not state["deferred"]
