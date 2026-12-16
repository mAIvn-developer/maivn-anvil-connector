from __future__ import annotations

from typing import Any

from maivn_anvil_connector.components.MaivnChatPanel import MaivnChatPanel
from maivn_anvil_connector.components.MessageList import MessageList


def _run(panel: Any, prompt: str = "Go") -> None:
    panel._composer.set_text(prompt)
    panel._on_send()
    for _ in range(30):
        panel._on_tick()
        if panel._session.is_done:
            break


def test_json_question_rejects_invalid_input_then_returns_a_structured_reply() -> None:
    panel: Any = MaivnChatPanel(demo=True, example="question_json")
    _run(panel)
    panel._composer.submit_text("{")
    assert "Enter valid JSON" in panel._composer._strip.html
    panel._composer.submit_text('{\n  "fields": ["renewal_date"]\n}')
    for _ in range(30):
        panel._on_tick()
        if panel._session.is_done:
            break
    assert panel._composer.question is None
    assert "renewal_date" in panel._transcript.html and "Raw JSON" in panel._transcript.html


def test_each_reply_keeps_its_own_visible_activity_and_scope() -> None:
    panel: Any = MaivnChatPanel(demo=True, example="agent_activity")
    _run(panel, "Investigate")
    assert 'class="maivn-run-evidence"' in panel._transcript.html
    assert "Scope" in panel._transcript.html and "Trace" in panel._transcript.html
    assert "search_help_center" in panel._transcript.html
    assert "writer" in panel._transcript.html
    _run(panel, "Another question")
    assert panel._transcript.html.count('class="maivn-run-evidence"') == 2
    assert panel._feed._count == 4
    assert panel._transcript.html.count("search_help_center") == 2
    messages: Any = MessageList()
    messages.finalize_assistant("No events", details={"duration_ms": 9})
    assert "maivn-run-evidence" not in messages.html


def test_a_newer_draft_survives_a_slow_successful_send() -> None:
    panel: Any = MaivnChatPanel(demo=True, example="basic_chat")
    call = panel._transport.call

    def edit_during_start(*args: Any, **kwargs: Any) -> Any:
        panel.set_text("New draft")
        return call(*args, **kwargs)

    panel._transport.call = edit_during_start
    panel.send_message("Original request")
    assert panel._composer.text == "New draft"
    assert panel.history == [{"role": "user", "content": "Original request"}]


def test_reply_shows_duration_tokens_and_details() -> None:
    messages: Any = MessageList()
    messages.finalize_assistant(
        "Done",
        details={
            "duration_ms": 4200,
            "token_usage": {"total_tokens": 1234, "input_tokens": 1000, "output_tokens": 234},
            "private_values": 2,
        },
    )
    html = messages.html
    assert "Done in 4.2 s · 1,234 tokens" in html
    assert "<dt>Input</dt><dd>1,000</dd>" in html
    assert "2 private values protected" in html


def test_files_render_with_download_and_raise_the_file() -> None:
    messages: Any = MessageList()
    events: list[dict[str, Any]] = []
    messages.set_event_handler("x-action", lambda **e: events.append(e))
    files = [{"filename": "<report>.csv", "mime_type": "text/csv", "size_bytes": 2048}]
    messages.finalize_assistant("Here you go", files=files)
    assert "&lt;report&gt;.csv" in messages.html and "CSV · 2.0 KB" in messages.html
    messages.download_file(0, 0)
    assert events == [{"action": "download", "file": files[0]}]


def test_error_explains_next_step_and_retry_replaces_the_reply() -> None:
    messages: Any = MessageList()
    messages.add_user("Import prices")
    messages.add_error("Too many requests right now.", "Wait a moment, then try again.", retry=True)
    assert "Wait a moment, then try again." in messages.html and "Try again" in messages.html
    assert messages.remove_last_reply()
    assert "Too many requests" not in messages.html and "Import prices" in messages.html


def test_panel_collects_files_usage_and_private_values_from_a_run() -> None:
    panel: Any = MaivnChatPanel(demo=True, example="returned_files")
    _run(panel)
    html = panel._transcript.html
    assert "renewals.csv" in html and "Download" in html
    assert "Done in" in html and "tokens" in html
    privacy: Any = MaivnChatPanel(demo=True, example="private_data")
    _run(privacy)
    assert "private values protected" in privacy._transcript.html


def test_panel_retry_reruns_the_last_message_and_reuse_fills_the_box() -> None:
    panel: Any = MaivnChatPanel(demo=True, example="run_error")
    _run(panel, "Import the price list")
    assert "Try again" in panel._transcript.html
    panel._on_action(action="retry")
    assert panel._messages[-1]["content"] == "Import the price list"
    for _ in range(30):
        panel._on_tick()
    panel._on_action(action="reuse", text="Edited request")
    assert panel._composer.text == "Edited request"


def test_download_fetches_the_checked_file() -> None:
    import anvil.media

    panel: Any = MaivnChatPanel(demo=True, example="returned_files")
    _run(panel)
    file = next(row for row in panel._transcript._rows if row.get("files"))["files"][0]
    panel._on_action(action="download", file=file)
    assert anvil.media.downloads[-1].name == "renewals.csv"


def test_the_clock_updates_elapsed_time_and_stops_when_the_run_ends() -> None:
    panel: Any = MaivnChatPanel(demo=True, example="basic_chat")
    seen: list[float] = []
    panel._transcript.set_elapsed = lambda seconds: seen.append(seconds)
    panel.send_message("Hi")
    panel._on_clock()
    assert seen and panel._clock.interval > 0
    for _ in range(10):
        panel._on_tick()
    panel._on_clock()
    assert len(seen) == 1 and panel._clock.interval == 0
