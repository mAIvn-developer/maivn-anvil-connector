from __future__ import annotations

from typing import Any

import pytest
from maivn_anvil_connector import drain, limits, registry, sessions, tables


class _StubAgent:
    name = "demo"

    def stream(self, messages: Any, **kwargs: Any) -> list[Any]:
        return []


def _setup() -> None:
    registry.reset()
    sessions.reset()
    limits.reset()
    registry.register_agent("demo", _StubAgent())


def test_start_session_returns_ids_and_binds_secret() -> None:
    _setup()
    result = sessions.start_session(agent_key="demo", messages=[])
    assert isinstance(result, dict)
    sid = result["session_id"]
    secret = result["session_secret"]
    assert len(sid) >= 16
    assert len(secret) >= 16
    assert sessions.owner_of(sid) == secret
    assert sessions.agent_key_of(sid) == "demo"


def test_first_session_write_already_claims_the_run_and_never_replaces_an_owner(monkeypatch):
    _setup()
    owners = []
    append = tables.append_event

    def record(sid, **kwargs):
        if kwargs["seq"] == 0:
            owners.append(dict(kwargs["payload"]))
        append(sid, **kwargs)

    monkeypatch.setattr(tables, "append_event", record)
    owner = sessions.start_session(agent_key="demo", messages=[])
    sid = owner["session_id"]
    session = tables.read_session(sid)
    assert len(owners) == 1
    assert owners[0]["status"] == "running" and owners[0]["run_id"] == session["run_id"]
    assert owners[0]["worker_started"] is False and owners[0]["task_id"] is None
    monkeypatch.setattr("secrets.token_urlsafe", lambda n: sid)
    with pytest.raises(RuntimeError, match="already exists"):
        sessions.start_session(agent_key="demo", messages=[])
    assert tables.read_session(sid) == session


def test_drain_rejects_wrong_secret() -> None:
    _setup()
    result = sessions.start_session(agent_key="demo", messages=[])
    sid = result["session_id"]
    tables.append_event(sid, seq=1, kind="status_message", payload={"data": {"text": "x"}})

    with pytest.raises(drain.NotAuthorizedError):
        drain.drain_events(session_id=sid, session_secret="wrong-secret", after_seq=0)


def test_drain_returns_events_for_holder() -> None:
    _setup()
    result = sessions.start_session(agent_key="demo", messages=[])
    sid = result["session_id"]
    secret = result["session_secret"]
    tables.append_event(sid, seq=1, kind="final", payload={"data": {"response": "done"}})
    rows = drain.drain_events(session_id=sid, session_secret=secret, after_seq=0)
    assert rows[0]["kind"] == "final"


def test_drain_authorizes_from_data_table_without_memory_binding() -> None:
    """Simulate drain on a fresh server instance that only sees Data Tables."""
    _setup()
    sid = "table-bound-session"
    secret = "table-bound-secret"
    tables.bind_session_owner(sid, secret)
    tables.append_event(sid, seq=1, kind="final", payload={"data": {"response": "done"}})
    rows = drain.drain_events(session_id=sid, session_secret=secret, after_seq=0)
    assert rows[0]["kind"] == "final"


def test_resume_requires_owner_same_agent_and_finished_run(monkeypatch) -> None:
    _setup()

    class Task:
        def get_id(self):
            return "task-1"

    monkeypatch.setattr("anvil.server.launch_background_task", lambda *a, **k: Task())
    result = sessions.start_session(agent_key="demo", messages=[])
    sid, secret = result["session_id"], result["session_secret"]
    with pytest.raises(drain.NotAuthorizedError):
        sessions.start_session(
            agent_key="demo", messages=[], session_id=sid, session_secret="wrong"
        )
    with pytest.raises(RuntimeError):
        sessions.start_session(agent_key="demo", messages=[], session_id=sid, session_secret=secret)
    tables.update_session(sid, status="complete")
    resumed = sessions.start_session(
        agent_key="demo", messages=[], session_id=sid, session_secret=secret
    )
    assert resumed == result


def test_unregistered_or_denied_agent_cannot_create_rows() -> None:
    _setup()
    registry.register_agent("denied", _StubAgent(), authorize=lambda: False)
    with pytest.raises(PermissionError):
        sessions.start_session(agent_key="denied", messages=[])
    with pytest.raises(registry.UnknownAgentError):
        sessions.start_session(agent_key="unknown", messages=[])
    assert list(tables.app_tables.maivn_events.search()) == []


def test_cancel_stops_task_and_uses_registered_callback(monkeypatch) -> None:
    _setup()
    stopped, remote = [], []
    registry.register_agent(
        "demo", _StubAgent(), cancel=lambda session_id: remote.append(session_id)
    )

    class Task:
        def get_id(self):
            return "task-1"

        def kill(self):
            stopped.append(True)

    monkeypatch.setattr("anvil.server.launch_background_task", lambda *a, **k: Task())
    monkeypatch.setattr("anvil.server.get_background_task", lambda _: Task(), raising=False)
    result = sessions.start_session(agent_key="demo", messages=[])
    tables.update_session(result["session_id"], sdk_session_id="sdk-session")
    sessions.cancel_session(**result)
    assert stopped == [True]
    assert remote == ["sdk-session"]


@pytest.mark.parametrize(
    ("status", "code", "ended"),
    [
        (409, "invoke_not_running", True),
        (409, "other_conflict", False),
        (503, "unavailable", False),
    ],
)
def test_cancel_distinguishes_a_finished_invoke_from_an_unknown_stop(status, code, ended):
    import anvil.server
    from maivn import MaivnHTTPError
    from maivn_anvil_connector import run_controller

    _setup()

    def cancel(sdk_id):
        raise MaivnHTTPError(status_code=status, code=code, reason="internal")

    registry.register_agent("demo", _StubAgent(), cancel=cancel)
    owner = sessions.start_session(agent_key="demo", messages=[])
    sid = owner["session_id"]
    task = anvil.server.get_background_task(tables.read_session(sid)["task_id"])
    tables.update_session(sid, sdk_session_id="finished")

    class Session:
        def cancel(self):
            return sessions.cancel_session(**owner)

    result = run_controller.stop_message(Session())
    assert result == ("The run had already ended." if ended else run_controller.STOP_UNCONFIRMED)
    assert task.killed and tables.read_session(sid)["status"] == "cancelled"


@pytest.mark.parametrize(("status", "kind"), [("complete", "final"), ("failed", "error")])
def test_late_cancel_preserves_terminal_and_only_recovers_unread_rows(status, kind) -> None:
    _setup()
    remote = []
    registry.register_agent("demo", _StubAgent(), cancel=remote.append)
    owner = sessions.start_session(agent_key="demo", messages=[])
    sid = owner["session_id"]
    tables.update_session(sid, sdk_session_id="finished-sdk-session")
    tables.append_next_event(sid, kind="assistant_chunk", payload={"data": {"text": "A"}})
    tables.finish_session(sid, status, events=[(kind, {"data": {"text": "AB"}})])
    before = tables.read_session(sid)
    assert sessions.cancel_session(**owner) == {"remote_cancelled": False, "finished": True}
    recovered = sessions.cancel_session(**owner, after_seq=1)
    assert recovered["rows"] == [{"seq": 2, "kind": kind, "payload": {"data": {"text": "AB"}}}]
    assert not remote and tables.read_session(sid) == before
    assert len(tables.read_events(sid, after_seq=0)) == 2
    with pytest.raises(sessions.NotAuthorizedError):
        sessions.cancel_session(session_id=sid, session_secret="wrong", after_seq=0)


def test_cancel_during_launch_kills_task_after_id_is_recorded(monkeypatch) -> None:
    _setup()
    stopped = []

    class Task:
        def get_id(self):
            return "race-task"

        def kill(self):
            stopped.append(True)

    def launch(_name, **kwargs):
        sid = kwargs["session_id"]
        tables.cancel_session(sid)
        return Task()

    monkeypatch.setattr("anvil.server.launch_background_task", launch)
    monkeypatch.setattr("anvil.server.get_background_task", lambda _: Task(), raising=False)
    sessions.start_session(agent_key="demo", messages=[])
    assert stopped == [True]


def test_drain_rechecks_agent_authorization() -> None:
    registry.reset()
    allowed = [True]
    registry.register_agent("demo", _StubAgent(), authorize=lambda: allowed[0])
    sessions.bind_owner("s1", "secret", agent_key="demo")
    allowed[0] = False
    with pytest.raises(PermissionError):
        drain.drain_events(session_id="s1", session_secret="secret", after_seq=0)


@pytest.mark.parametrize("termination", ["completed", "failed", "killed", "missing"])
def test_idle_task_recovery_publishes_one_error_and_releases_the_session(monkeypatch, termination):
    import anvil.server

    _setup()
    owner = sessions.start_session(agent_key="demo", messages=[])
    sid = owner["session_id"]
    task = anvil.server.get_background_task(tables.read_session(sid)["task_id"])
    tables.put_interrupt(sid, interrupt_id="q", prompt="?", input_type="text", choices=None)
    monkeypatch.setattr(drain, "_IDLE_SECONDS", 0)
    assert drain.drain_events(**owner, after_seq=0) == []  # Live approval.
    assert tables.interrupt_exists(sid, "q")
    monkeypatch.setattr(task, "get_termination_status", lambda: termination)
    rows = drain.drain_events(**owner, after_seq=0)
    assert len(rows) == 1 and rows[0]["payload"]["data"]["code"] == "task_ended"
    assert not tables.interrupt_exists(sid, "q")
    assert not drain.drain_events(**owner, after_seq=rows[0]["seq"])
    assert sessions.start_session(**owner, agent_key="demo", messages=[]) == owner


def test_idle_check_cannot_overwrite_a_followup(monkeypatch):
    import anvil.server

    _setup()
    owner = sessions.start_session(agent_key="demo", messages=[])
    sid = owner["session_id"]
    task = anvil.server.get_background_task(tables.read_session(sid)["task_id"])
    monkeypatch.setattr(drain, "_IDLE_SECONDS", 0)

    def completed():
        tables.finish_session(sid, "complete", events=[("final", {"data": {"text": "A"}})])
        sessions.start_session(**owner, agent_key="demo", messages=[])
        return "completed"

    monkeypatch.setattr(task, "get_termination_status", completed)
    assert [r["kind"] for r in drain.drain_events(**owner, after_seq=0)] == ["final"]
    assert tables.read_session(sid)["status"] == "running"


def test_cancel_works_even_if_local_kill_fails_and_tallies_once(monkeypatch, capsys):
    import anvil.server
    from maivn_anvil_connector import runner

    _setup()
    monkeypatch.setenv("MAIVN_ANVIL_LOCAL_SHOWCASE", "1")
    remote = []
    key = "ask_maivn_docs"
    registry.register_agent(key, _StubAgent(), cancel=remote.append)
    owner = sessions.start_session(agent_key=key, messages=[{"content": "hello"}])
    sid = owner["session_id"]
    task = anvil.server.get_background_task(tables.read_session(sid)["task_id"])
    tables.update_session(sid, sdk_session_id="sdk-first")

    def fail():
        raise RuntimeError("sensitive failure")

    monkeypatch.setattr(task, "kill", fail)
    assert sessions.cancel_session(**owner)["remote_cancelled"]
    assert remote == ["sdk-first"] and "sensitive failure" not in capsys.readouterr().out
    name, _, kwargs = anvil.server._background[-1]
    assert name == "maivn_settle_usage" and kwargs["sdk_session_id"] == "sdk-first"
    assert kwargs["ended"] is True
    monkeypatch.setattr(runner, "_platform_usage", lambda _, **kw: {"total_tokens": 31})
    runner.maivn_settle_usage(**kwargs)
    runner.maivn_settle_usage(**kwargs)
    assert limits._today()[2]["tokens"] == 31
