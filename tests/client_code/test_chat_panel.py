from __future__ import annotations

from typing import Any

import pytest
from maivn_anvil_connector.components.MaivnChatPanel import MaivnChatPanel


def test_demo_runs_without_server(monkeypatch):
    import maivn_anvil_connector.components.MaivnChatPanel as module

    def fail(*args, **kwargs):
        raise AssertionError("demo called server")

    monkeypatch.setattr(module, "_server_call", fail)
    panel: Any = MaivnChatPanel(agent_key="basic_chat", example="basic_chat", demo=True)
    panel._composer._text.text = "hello"
    panel._on_send()
    for _ in range(10):
        panel._on_tick()
    assert panel._session is not None and panel._session.is_done
    assert panel._composer._text.enabled
    assert "demo" in panel._transcript.html.lower()


def test_a_failed_poll_cannot_attach_the_old_final_to_a_new_question(monkeypatch):
    import maivn_anvil_connector.components.MaivnChatPanel as module
    from maivn_anvil_connector import drain, registry, sessions, tables

    class StubAgent:
        def stream(self, messages, **kwargs):
            return []

    for field in ("_agents", "_callbacks", "_ceilings"):
        monkeypatch.setattr(registry, field, {})
    registry.register_agent("support", StubAgent())
    drains = []

    def call(fn, **kwargs):
        if fn == "maivn_start_session":
            return sessions.start_session(**kwargs)
        assert fn == "maivn_drain_events"
        drains.append(kwargs["after_seq"])
        if len(drains) == 1:
            raise RuntimeError("temporary drain failure")
        return drain.drain_events(**kwargs)

    monkeypatch.setattr(module, "_server_call", call)
    panel: Any = MaivnChatPanel(agent_key="support")
    panel.send_message("Question A")
    sid = panel._session.session_id
    panel._on_tick()

    assert panel.busy and panel._timer.interval == 0.5
    panel.set_text("Question B")
    panel._on_send()
    panel.retry()
    assert panel.history == [{"role": "user", "content": "Question A"}]

    def final(text):
        return "final", {"data": {"response": text}}

    assert tables.finish_session(sid, "complete", events=[final("Reply A")])
    panel._on_tick()
    assert not panel.busy
    assert drains == [0, 0]
    panel._on_send()
    assert panel._session.session_id == sid

    tables.append_next_event(
        sid, kind="assistant_chunk", payload={"data": {"text": "Reply B in progress"}}
    )
    panel._on_tick()
    assert panel.busy and "Reply B in progress" in panel._transcript.html
    assert tables.finish_session(sid, "complete", events=[final("Reply B")])
    panel._on_tick()
    assert not panel.busy and panel._timer.interval == 0
    assert panel.history == [
        {"role": "user", "content": "Question A"},
        {"role": "assistant", "content": "Reply A"},
        {"role": "user", "content": "Question B"},
        {"role": "assistant", "content": "Reply B"},
    ]


def test_exhausted_polls_recover_saved_reply_without_resubmitting(monkeypatch):
    import maivn_anvil_connector.components.MaivnChatPanel as module
    from maivn_anvil_connector import registry, sessions, tables

    for field in ("_agents", "_callbacks", "_ceilings"):
        monkeypatch.setattr(registry, field, {})
    registry.register_agent("support", object())
    starts = []

    def call(fn, **kwargs):
        if fn == "maivn_start_session":
            starts.append(kwargs)
            return sessions.start_session(**kwargs)
        if fn == "maivn_cancel_session":
            return sessions.cancel_session(**kwargs)
        raise RuntimeError("simulated lost poll")

    monkeypatch.setattr(module, "_server_call", call)
    panel: Any = MaivnChatPanel(agent_key="support")
    panel.send_message("One question")
    sid = panel._session.session_id
    tables.finish_session(
        sid, "complete", events=[("final", {"data": {"response": "Saved reply"}})]
    )
    for _ in range(4):
        panel._on_tick()
    assert len(starts) == 1 and not panel.busy and panel._timer.interval == 0
    assert panel.history[-1] == {"role": "assistant", "content": "Saved reply"}
    assert panel._session.session_id == sid and panel._session.cursor == 1
    assert "Could not retrieve" not in panel._transcript.html


@pytest.mark.parametrize("cancel_result", [False, RuntimeError("private stop detail")])
def test_exhausted_polls_detach_before_retry(monkeypatch, cancel_result):
    import maivn_anvil_connector.components.MaivnChatPanel as module

    starts = []
    cancels = []
    drains = []

    def call(fn, **kwargs):
        if fn == "maivn_start_session":
            starts.append(kwargs)
            return {"session_id": f"run-{len(starts)}", "session_secret": "secret"}
        if fn == "maivn_cancel_session":
            cancels.append(kwargs["session_id"])
            if isinstance(cancel_result, Exception):
                raise cancel_result
            return {"remote_cancelled": cancel_result}
        drains.append((kwargs["session_id"], kwargs["after_seq"]))
        if kwargs["session_id"] == "run-1":
            raise RuntimeError("private drain detail")
        return [{"seq": 1, "kind": "final", "payload": {"data": {"response": "New reply"}}}]

    monkeypatch.setattr(module, "_server_call", call)
    panel: Any = MaivnChatPanel(agent_key="support")
    panel.send_message("One question")
    for interval in (0.5, 1.0, 2.0):
        panel._on_tick()
        assert panel.busy and not panel._composer._text.enabled
        assert panel._timer.interval == interval

    panel._on_tick()
    assert not panel.busy and panel._timer.interval == 0 and panel._composer._text.enabled
    assert "The agent may still be running" in panel._transcript.html
    assert "private" not in panel._transcript.html
    assert drains == [("run-1", 0)] * 4
    assert cancels == ["run-1"]

    panel.retry()
    assert "session_id" not in starts[-1]
    panel._on_tick()
    assert drains[-1] == ("run-2", 0)
    assert panel.history == [
        {"role": "user", "content": "One question"},
        {"role": "assistant", "content": "New reply"},
    ]


def test_start_failure_preserves_the_draft_for_one_retry(monkeypatch):
    import maivn_anvil_connector.components.MaivnChatPanel as module

    starts = []

    def call(fn, **kwargs):
        assert fn == "maivn_start_session"
        starts.append(list(kwargs["messages"]))
        if len(starts) == 1:
            raise RuntimeError("connection failed")
        return {"session_id": "retry", "session_secret": "secret"}

    monkeypatch.setattr(module, "_server_call", call)
    panel: Any = MaivnChatPanel(agent_key="demo")
    panel.set_text("Keep this draft")
    panel._on_send()

    assert panel._composer.text == "Keep this draft"
    assert panel._composer._text.enabled
    assert not panel._messages
    panel._on_send()
    assert starts == [[{"role": "user", "content": "Keep this draft"}]] * 2
    assert panel._transcript.html.count("Keep this draft") == 1
    assert not panel._composer.text


def test_stop_during_start_cancels_the_newly_returned_session(monkeypatch):
    import maivn_anvil_connector.components.MaivnChatPanel as module

    calls = []

    def call(fn, **kwargs):
        calls.append((fn, kwargs))
        if fn == "maivn_start_session":
            panel.cancel()
            return {"session_id": "new", "session_secret": "secret"}
        return None

    monkeypatch.setattr(module, "_server_call", call)
    panel: Any = MaivnChatPanel(agent_key="demo")
    starts = []
    panel.set_event_handler("x-started", lambda **e: starts.append(e))
    panel.set_text("Start then stop")
    panel._on_send()

    assert not starts
    assert calls[-1] == ("maivn_cancel_session", {"session_id": "new", "session_secret": "secret"})
    assert panel._timer.interval == 0
    assert panel._composer._text.enabled


def test_cancel_stops_timer_and_unlocks_composer():
    panel: Any = MaivnChatPanel(agent_key="basic_chat", example="basic_chat", demo=True)
    panel._composer._text.text = "hello"
    panel._on_send()
    panel.cancel()
    assert panel._timer.interval == 0
    assert panel._composer._text.enabled
    assert panel._session is not None and panel._session.is_done
    assert "The run was stopped." in panel._transcript.html
    assert "may still be running" not in panel._transcript.html


def test_assistant_snapshot_replaces_previous_text():
    from maivn_anvil_connector.events import MaivnEvent

    panel: Any = MaivnChatPanel()
    panel._on_chunk(MaivnEvent(1, "assistant_chunk", "first", None, {}))
    panel._on_update(MaivnEvent(2, "assistant_update", "first second", None, {}))
    assert panel._current_text == "first second"
    assert "first second" in panel._transcript.html


def test_a_batch_paints_once_and_short_tails_and_replacements_are_immediate(monkeypatch):
    import maivn_anvil_connector.components.MaivnChatPanel as module
    import maivn_anvil_connector.components.MessageList as messages

    def row(seq, kind, text, **data):
        return {"seq": seq, "kind": kind, "payload": {"data": {"text": text, **data}}}

    large = "a" * 600
    batches = [
        [row(1, "assistant_chunk", large[:300]), row(2, "assistant_chunk", large[300:])],
        [row(3, "assistant_chunk", " short tail")],
        [row(4, "assistant_update", large + " short tail plus")],
        [row(5, "assistant_chunk", "Replacement", replace_content=True)],
        [],
        [row(6, "final", "Final answer")],
    ]

    def call(fn, **kwargs):
        if fn == "maivn_start_session":
            return {"session_id": "one", "session_secret": "secret"}
        return batches.pop(0)

    renders = []
    render_markdown = messages.render_markdown

    def record(text, **kwargs):
        renders.append(text)
        return render_markdown(text, **kwargs)

    monkeypatch.setattr(module, "_server_call", call)
    monkeypatch.setattr(messages, "render_markdown", record)
    panel: Any = MaivnChatPanel(agent_key="support")
    panel.send_message("Question")
    for expected in (large, large + " short tail", large + " short tail plus", "Replacement"):
        panel._on_tick()
        assert expected in panel._transcript.html
        assert renders[-1] == expected
    assert len(renders) == 4 and large not in panel._transcript.html

    panel._on_tick()
    panel._on_clock()
    assert len(renders) == 4
    panel._on_tick()
    assert "Final answer" in panel._transcript.html and "Replacement" not in panel._transcript.html
    assert renders[-1] == "Final answer" and len(renders) == 5


def test_followup_accepts_a_saved_long_answer_and_keeps_it_visible(monkeypatch):
    import maivn_anvil_connector.components.MaivnChatPanel as module
    from maivn_anvil_connector import limits

    long_reply = "a" * 4001
    outgoing = []

    def call(fn, **kwargs):
        assert fn == "maivn_start_session"
        outgoing.extend(limits.showcase_history(kwargs["messages"]))
        return {"session_id": "follow-up", "session_secret": "secret"}

    monkeypatch.setattr(module, "_server_call", call)
    panel: Any = MaivnChatPanel(agent_key="ask_maivn_docs")
    old_thread = [
        {"role": "user", "content": "First question"},
        {"role": "assistant", "content": long_reply},
    ]
    panel.load_history(old_thread)
    panel.send_message("Can you show an example?")

    assert panel.busy and long_reply in panel._transcript.html
    assert panel.history == outgoing
    assert panel.history[:2] == old_thread


def test_stopping_a_partial_settles_it_before_the_next_stream():
    panel: Any = MaivnChatPanel(demo=True, example="basic_chat")
    panel.send_message("First")
    panel._on_tick()
    assert "maivn-msg-streaming" in panel._transcript.html

    panel.cancel()
    assert "maivn-msg-streaming" not in panel._transcript.html
    panel.send_message("Second")
    panel._on_tick()
    rows = panel._transcript._rows
    assert [i for i, row in enumerate(rows) if row.get("state") == "streaming"] == [4]
    assert 'data-message-index="4"' in panel._transcript.html


@pytest.mark.parametrize("stop", ["local", "cancelled", "error", "session_end"])
def test_unanswered_request_is_only_sent_again_on_retry(monkeypatch, stop):
    import maivn_anvil_connector.components.MaivnChatPanel as module

    sent = []

    def call(fn, **kwargs):
        if fn == "maivn_start_session":
            sent.append(list(kwargs["messages"]))
            return {"session_id": "session", "session_secret": "secret"}
        if fn == "maivn_cancel_session":
            return {"remote_cancelled": True}
        return [{"seq": 1, "kind": stop, "payload": {"data": {"text": "Stopped"}}}]

    monkeypatch.setattr(module, "_server_call", call)
    panel: Any = MaivnChatPanel(agent_key="support")
    prior = [{"role": "user", "content": "First"}, {"role": "assistant", "content": "Done"}]
    panel.load_history(prior)
    attachment = object()
    panel._begin_run({"role": "user", "content": "Discard this", "attachments": [attachment]})
    if stop == "local":
        panel.cancel()
    else:
        panel._on_tick()

    assert panel.history == prior
    assert "Discard this" in panel._transcript.html
    panel.retry()
    assert sent[1] == sent[0]
    assert panel._transcript.html.count("Discard this") == 1
    panel.cancel()
    panel.send_message("New question")
    assert sent[-1] == prior + [{"role": "user", "content": "New question"}]
    assert panel.history == sent[-1]
    assert "Discard this" in panel._transcript.html


def test_inflight_poll_cannot_unlock_the_composer_while_stop_is_pending(monkeypatch):
    import maivn_anvil_connector.components.MaivnChatPanel as module

    poll = module.run_controller.poll_once
    pending = []
    states = []

    def pause_poll(*args):
        pending.append(lambda: poll(*args))

    def call(fn, **kwargs):
        if fn == "maivn_start_session":
            return {"session_id": "sid", "session_secret": "secret"}
        assert fn == "maivn_cancel_session"
        pending.pop()()  # The earlier poll resumes after detach, before cancel returns.
        states.append((panel.busy, panel._composer._text.enabled, panel._transcript.html))
        return {"remote_cancelled": True}

    monkeypatch.setattr(module, "_server_call", call)
    monkeypatch.setattr(module.run_controller, "poll_once", pause_poll)
    panel: Any = MaivnChatPanel(agent_key="support")
    panel.send_message("First question")
    panel._on_tick()
    panel.cancel()
    assert states[0][:2] == (True, False)
    assert "Stopping" in states[0][2]
    assert "Try again" in panel._transcript.html
    assert not panel.busy and panel._composer._text.enabled
    panel.retry()
    assert panel.history == [{"role": "user", "content": "First question"}]


def test_stopping_on_a_markdown_prefix_leaves_no_empty_heading():
    from maivn_anvil_connector.events import MaivnEvent

    panel: Any = MaivnChatPanel(demo=True, example="basic_chat")
    panel.send_message("Show me")
    panel._on_chunk(MaivnEvent(1, "assistant_chunk", "##", None, {}))
    assert "maivn-msg-streaming" not in panel._transcript.html
    panel._on_chunk(MaivnEvent(2, "assistant_chunk", " Hello", None, {}))
    assert "Hello" in panel._transcript.html
    panel.cancel()
    assert "Hello" in panel._transcript.html


def test_stop_and_send_during_dispatch_skips_remaining_old_events(monkeypatch):
    import maivn_anvil_connector.components.MaivnChatPanel as module

    starts = []

    def row(seq, kind, text):
        return {"seq": seq, "kind": kind, "payload": {"data": {"text": text}}}

    def call(fn, **kwargs):
        if fn == "maivn_start_session":
            starts.append(kwargs)
            return {"session_id": f"run-{len(starts)}", "session_secret": "secret"}
        if fn == "maivn_cancel_session":
            return {"remote_cancelled": True}
        if kwargs["session_id"] == "run-1":
            return [row(1, "assistant_chunk", "First partial"), row(2, "final", "Stale")]
        return [row(1, "assistant_chunk", "Current partial"), row(2, "final", "Current")]

    def handle(event, **kwargs):
        if event.text == "First partial":
            panel.cancel()
            panel.send_message("Question B")

    monkeypatch.setattr(module, "_server_call", call)
    panel: Any = MaivnChatPanel(agent_key="support")
    panel.set_event_handler("event", handle)
    panel.send_message("Question A")
    panel._on_tick()

    assert panel.busy and panel._timer.interval == 0.2
    assert starts[-1]["messages"] == [{"role": "user", "content": "Question B"}]
    assert panel.history[-1]["content"] == "Question B"
    assert "Stale" not in panel._transcript.html

    panel._on_tick()
    assert not panel.busy and panel._timer.interval == 0
    assert panel.history[-1] == {"role": "assistant", "content": "Current"}
