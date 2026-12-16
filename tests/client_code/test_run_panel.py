from __future__ import annotations

import json
from typing import Any

import pytest
from maivn_anvil_connector.components.MaivnRunPanel import MaivnRunPanel


def _drain(panel: Any) -> None:
    for _ in range(40):
        panel._on_tick()
        if panel._session.is_done:
            break


def _capture(panel: Any) -> list[tuple[str, dict[str, Any]]]:
    seen: list[tuple[str, dict[str, Any]]] = []
    for name in ("started", "question", "finished", "failed"):
        panel.set_event_handler(name, lambda name=name, **e: seen.append((name, e)))
    return seen


def test_workflow_run_returns_a_typed_result_without_any_chat() -> None:
    panel: Any = MaivnRunPanel(demo=True, example="structured_output", title="Renewals")
    seen = _capture(panel)
    panel.start("Find renewals", data={"quarter": "Q3"})
    assert panel.status == "running" and "Renewals" in panel._header.html
    _drain(panel)
    assert panel.status == "done" and panel.result["accounts"]
    assert [name for name, _ in seen] == ["started", "finished"]
    finished = seen[-1][1]
    assert finished["result"] == panel.result and "duration_ms" in finished["details"]
    assert "Run again" in panel._header.html
    assert "maivn-msg-user" not in panel._output.html  # No chat turn is shown.


def test_hiding_activity_also_hides_the_completed_trace() -> None:
    panel: Any = MaivnRunPanel(demo=True, example="agent_activity")
    panel.start("Review")
    _drain(panel)
    assert "maivn-run-evidence" in panel._output.html
    panel.show_activity = False
    assert "maivn-run-evidence" not in panel._output.html and not panel._feed.visible
    assert "Done in" in panel._output.html or "tokens" in panel._output.html
    panel.show_activity = True
    assert "maivn-run-evidence" in panel._output.html and panel._feed.visible


def test_the_input_data_reaches_the_agent_as_json(monkeypatch: Any) -> None:
    import maivn_anvil_connector.components.MaivnRunPanel as module

    sent: list[Any] = []
    original = module.MaivnSession.start

    def start(self: Any, messages: Any) -> Any:
        sent.append(messages)
        return original(self, messages=messages)

    monkeypatch.setattr(module.MaivnSession, "start", start)
    panel: Any = MaivnRunPanel(demo=True, example="basic_chat")
    panel.start("Summarize", data={"ids": [1, 2]})
    first = panel._session
    panel.retry()  # Ignored while busy.
    _drain(panel)
    panel.retry()
    assert panel._session is not first  # Every run starts fresh.
    assert len(sent) == 2 and sent[0] == sent[1]
    assert sent[0][0]["content"].startswith("Summarize\n\nInput:\n```json\n")
    assert json.dumps({"ids": [1, 2]}, indent=2) in sent[0][0]["content"]
    with pytest.raises(ValueError):
        MaivnRunPanel(demo=True).start("")


def test_questions_use_the_answer_control_then_the_run_continues() -> None:
    panel: Any = MaivnRunPanel(demo=True, example="question_choice")
    seen = _capture(panel)
    panel.start("Summarize tickets")
    _drain(panel)
    assert panel.status == "asking" and panel._composer.visible
    assert seen[-1][0] == "question"
    panel._composer.choose_option(0)
    panel._composer._on_send()
    _drain(panel)
    assert panel.status == "done" and not panel._composer.visible
    assert "Short" in panel._output.html  # The answer, as its label.


def test_failures_and_stops_report_what_happened() -> None:
    panel: Any = MaivnRunPanel(demo=True, example="run_error")
    seen = _capture(panel)
    panel.start("Import prices")
    _drain(panel)
    assert panel.status == "failed" and seen[-1][0] == "failed"
    assert seen[-1][1]["code"] == "rate_limited" and "Try again" in panel._output.html
    assert "Run again" not in panel._header.html
    panel._on_action(action="retry")
    assert panel.busy and panel.status == "running"
    _drain(panel)
    assert panel.status == "failed"
    stopped: Any = MaivnRunPanel(demo=True, example="question_text")
    stopped.start("Go")
    _drain(stopped)
    stopped.cancel()
    assert stopped.status == "stopped" and not stopped._composer.visible


def test_stopping_while_an_answer_is_sending_does_not_crash(monkeypatch: Any) -> None:
    import maivn_anvil_connector.components.MaivnRunPanel as module

    panel: Any = MaivnRunPanel(demo=True, example="question_text")
    panel.start("Go")
    _drain(panel)
    assert panel.status == "asking"

    def send_then_stop(*args: Any) -> bool:
        panel.cancel()  # The person presses Stop before the server answers.
        return True

    monkeypatch.setattr(module.run_controller, "send_answer", send_then_stop)
    panel._on_answer(value="anything")
    assert panel.status == "stopped" and not panel._composer.visible


def test_a_download_with_no_file_is_ignored() -> None:
    panel: Any = MaivnRunPanel(demo=True, example="returned_files")
    panel.start("Export")
    _drain(panel)
    panel._on_action(action="download", file={})
    assert "could not be downloaded" not in panel._output.html


def test_turning_activity_back_on_shows_the_feed_again() -> None:
    panel: Any = MaivnRunPanel(demo=True, example="agent_activity")
    panel.start("Summarize")
    _drain(panel)
    assert panel._feed.visible
    panel.show_activity = False
    assert not panel._feed.visible
    panel.show_activity = True
    assert panel._feed.visible


def test_stop_during_start_uses_returned_id_and_suppresses_started(monkeypatch: Any) -> None:
    import maivn_anvil_connector.components.MaivnRunPanel as module

    calls = []

    def call(fn, **kwargs):
        calls.append((fn, kwargs))
        if fn == "maivn_start_session":
            panel.cancel()
            return {"session_id": "new", "session_secret": "secret"}
        return {"remote_cancelled": True}

    monkeypatch.setattr(module, "_server_call", call)
    panel: Any = MaivnRunPanel(agent_key="support")
    seen = _capture(panel)
    panel.start("Work")

    assert calls[-1] == ("maivn_cancel_session", {"session_id": "new", "session_secret": "secret"})
    assert [name for name, _ in seen] == ["failed"]
    assert panel.status == "stopped" and not panel.busy
    assert panel._timer.interval == panel._clock.interval == 0
    assert panel._session.is_done and seen[-1][1]["code"] == "cancelled"


def test_terminal_recovery_preserves_workflow_result(monkeypatch: Any) -> None:
    import maivn_anvil_connector.components.MaivnRunPanel as module

    def call(fn, **kwargs):
        if fn == "maivn_start_session":
            return {"session_id": "sid", "session_secret": "secret"}
        if fn == "maivn_drain_events":
            raise RuntimeError("interrupted")
        assert fn == "maivn_cancel_session" and kwargs["after_seq"] == 0
        data = {"response": "Saved", "result": {"accounts": 3}}
        return {"finished": True, "rows": [{"seq": 1, "kind": "final", "payload": {"data": data}}]}

    monkeypatch.setattr(module, "_server_call", call)
    panel: Any = MaivnRunPanel(agent_key="support")
    seen = _capture(panel)
    panel.start("Summarize")
    _drain(panel)
    assert panel.result == {"accounts": 3} and panel.text == "Saved"
    assert panel._timer.interval == 0 and panel.status == "done"
    assert [name for name, _ in seen] == ["started", "finished"]


def test_late_final_from_a_stopped_run_cannot_stop_the_new_timer(monkeypatch: Any) -> None:
    import maivn_anvil_connector.components.MaivnRunPanel as module

    starts = []
    published = []

    def final(text):
        return [{"seq": 1, "kind": "final", "payload": {"data": {"response": text}}}]

    def call(fn, **kwargs):
        if fn == "maivn_start_session":
            starts.append(kwargs)
            return {"session_id": f"run-{len(starts)}", "session_secret": "secret"}
        if fn == "maivn_cancel_session":
            return {"remote_cancelled": False}
        if kwargs["session_id"] == "run-1":
            panel.cancel()
            assert "The agent may still be running" in panel._output.html
            panel.retry()
            return final("stale final")
        return final("current final")

    monkeypatch.setattr(module, "_server_call", call)
    panel: Any = MaivnRunPanel(agent_key="support")
    seen = _capture(panel)
    panel.set_event_handler("event", lambda event, **e: published.append(event.text))
    panel.start("Work")
    panel._on_tick()

    assert panel.status == "running" and panel._timer.interval == 0.2
    assert [name for name, _ in seen] == ["started", "failed", "started"]
    assert "The agent may still be running" in seen[1][1]["message"]
    assert not published

    panel._on_tick()
    assert panel.status == "done" and panel._timer.interval == 0
    assert panel.text == "current final" and published == ["current final"]


def test_finished_handler_can_start_another_run(monkeypatch: Any) -> None:
    import maivn_anvil_connector.components.MaivnRunPanel as module

    starts = []

    def call(fn, **kwargs):
        if fn == "maivn_start_session":
            starts.append(kwargs)
            return {"session_id": f"run-{len(starts)}", "session_secret": "secret"}
        assert fn == "maivn_drain_events"
        return [{"seq": 1, "kind": "final", "payload": {"data": {"text": "finished"}}}]

    monkeypatch.setattr(module, "_server_call", call)
    panel: Any = MaivnRunPanel(agent_key="support")
    events = []
    panel.set_event_handler("event", lambda event, **e: events.append(event.text))
    panel.set_event_handler("finished", lambda **e: panel.start("Next task"))
    panel.start("First task")
    panel._on_tick()

    assert len(starts) == 2
    assert panel.status == "running" and panel._timer.interval == 0.2
    assert not events
