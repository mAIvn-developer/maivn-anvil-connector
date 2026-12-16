# pyright: strict
from __future__ import annotations

from typing import Any

from maivn_anvil_connector.components.MessageList import MessageList


def test_processing_indicator_is_rendered_and_cleared() -> None:
    transcript = MessageList()
    transcript.show_processing()
    assert "maivn-msg-processing" in transcript.html
    transcript.hide_processing()
    assert "maivn-msg-processing" not in transcript.html


def test_only_final_citations_are_clickable() -> None:
    from maivn_anvil_connector.components.MessageList import MessageList

    messages: Any = MessageList()
    messages.update_streaming("[Source](https://developer.maivn.io/docs)")
    assert "<a " not in messages.html
    messages.finalize_assistant("[Source](https://developer.maivn.io/docs)")
    assert "<a " in messages.html


def test_final_tool_text_is_not_displayed_twice() -> None:
    messages: Any = MessageList()
    messages.finalize_assistant('"Preview approved."', "Preview approved.")
    assert messages.html.count("<p>Preview approved.</p>") == 1
    assert '<span class="maivn-message-source" hidden>Preview approved.</span>' in messages.html
    assert "maivn-result" not in messages.html
    messages.finalize_assistant("Counted records", {"count": 3})
    assert "maivn-result" in messages.html


def test_custom_empty_state_escapes_markup() -> None:
    messages: Any = MessageList(empty_title="<Hello>", empty_message="Try & ask")
    assert "&lt;Hello&gt;" in messages.html
    assert "Try &amp; ask" in messages.html
    messages.add_user("Hi")
    assert 'class="maivn-msg-role">You' in messages.html
    assert "&lt;Hello&gt;" not in messages.html


def test_user_text_is_literal_and_completed_message_copy_is_escaped() -> None:
    messages: Any = MessageList()
    messages.add_user("**literal**\n<script>")
    assert "**literal**\n&lt;script&gt;" in messages.html
    assert "<strong>literal</strong>" not in messages.html
    messages.update_streaming("Partial")
    assert 'aria-label="Copy message"' not in messages.html
    messages.finalize_assistant("**Done** <script>")
    assert (
        '<span class="maivn-message-source" hidden>**Done** &lt;script&gt;</span>' in messages.html
    )
    assert "<script>" not in messages.html


def test_interrupt_record_is_safe_and_structured_result_matches_studio() -> None:
    messages: Any = MessageList()
    messages.add_interrupt_answer("<question>", "<answer>")
    messages.finalize_assistant("Ready", {"count": 3, "name": "<b>", "items": [True, None]})
    html = messages.html
    assert "&lt;answer&gt;" in html
    # Studio's naming: data beside a written reply is a result.
    assert "<h3>Structured Result</h3>" in html
    assert "Object · 3 fields" in html and "Array · 2 items" in html
    assert 'data-value-type="number">3<' in html
    assert 'data-value-type="string">&quot;&lt;b&gt;&quot;<' in html
    assert 'data-value-type="boolean">true<' in html
    assert "<b>" not in html
    # The raw JSON stays available behind the Raw switch.
    assert "&quot;count&quot;: 3" in html and "maivn-structured-toggle" in html


def test_message_actions_distinguish_your_text_markdown_and_json() -> None:
    messages: Any = MessageList()
    messages.add_user("Please <explain> this")
    assert 'aria-label="Copy your message"' in messages.html
    assert "Please &lt;explain&gt; this" in messages.html
    messages.update_streaming("**Work")
    assert 'class="maivn-rich-toggle"' not in messages.html
    messages.finalize_assistant("**Done** <script>", {"ok": True})
    html = messages.html
    assert 'class="maivn-rich-toggle"' in html and "Raw JSON" in html
    assert 'aria-label="Copy structured output"' in html
    assert 'role="status"' in html and "<script>" not in html
    messages.toggle_view(1, "rich")
    messages.toggle_view(1, "structured")
    messages.add_user("Next")
    assert 'class="maivn-written" hidden' in messages.html and 'data-view="raw"' in messages.html
    messages.toggle_view(1, "rich")
    messages.add_user("Another")
    assert (
        'class="maivn-written" hidden' not in messages.html and 'data-view="raw"' in messages.html
    )
    messages.clear()
    messages.add_user("")
    assert "Copy your message" not in messages.html


def test_a_typed_answer_on_its_own_is_the_structured_output() -> None:
    messages: Any = MessageList()
    messages.finalize_assistant("", {"ok": True})
    assert "<h3>Structured Output</h3>" in messages.html
    assert 'aria-label="Copy message"' not in messages.html


def test_reply_is_unlabelled_and_the_persons_turn_is_named() -> None:
    messages: Any = MessageList()
    messages.add_user("Hi")
    messages.finalize_assistant("Hello")
    assert messages.html.count('class="maivn-msg-role"') == 1
    assert 'aria-label="Assistant message"' in messages.html
    messages.update_streaming("More")
    assert 'data-tone="streaming">Streaming<' in messages.html


def test_a_partial_reply_stops_saying_streaming_once_the_run_fails() -> None:
    messages: Any = MessageList()
    messages.add_user("Import the prices.")
    messages.update_streaming("Starting the import")
    assert "maivn-msg-streaming" in messages.html
    messages.add_error("Too many requests right now.", "Wait a moment.", retry=True)
    assert "Starting the import" in messages.html
    assert "maivn-msg-streaming" not in messages.html
