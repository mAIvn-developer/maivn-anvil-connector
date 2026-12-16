from __future__ import annotations

from typing import Any

from maivn_anvil_connector.components.MaivnChatPanel import MaivnChatPanel
from maivn_anvil_connector.events import MaivnEvent


def _question(interrupt_id: str, **spec: Any) -> MaivnEvent:
    data = {"interrupt_id": interrupt_id, "prompt": "Continue?", **spec}
    return MaivnEvent(1, "interrupt_required", "", None, {"data": data})


class _Session:
    def __init__(self, fail_first: bool = False) -> None:
        self.calls: list[tuple[str, str]] = []
        self.fail_first = fail_first
        self.is_done = False

    def submit_interrupt(self, interrupt_id: str, response: str) -> None:
        self.calls.append((interrupt_id, response))
        if self.fail_first and len(self.calls) == 1:
            raise RuntimeError("failed")

    def cancel(self) -> None: ...


def test_questions_take_over_the_composer_in_place_and_queue() -> None:
    panel: Any = MaivnChatPanel()
    panel._composer.set_text("draft")
    panel._session = _Session(fail_first=True)
    panel._on_interrupt(_question("one", input_type="boolean"))
    panel._on_interrupt(_question("two", input_type="choice", choices=["A", "B"]))
    composer = panel._composer
    # The composer is still there, now asking the first question.
    assert composer.question["interrupt_id"] == "one"
    assert "Continue?" in composer._strip.html and "<kbd" in composer._strip.html
    assert not composer._send.enabled  # Nothing chosen yet.
    composer.choose_option(0)
    assert composer._send.enabled
    composer._on_send()
    assert "Could not send your answer" in composer._strip.html  # First submit failed.
    composer._on_send()
    assert panel._session.calls[-1] == ("one", "yes")
    assert composer.question["interrupt_id"] == "two"
    composer.choose_option(1)
    composer._on_send()
    assert panel._session.calls[-1] == ("two", "B")
    assert composer.question is None and composer.text == "draft"
    assert "Response sent" in panel._transcript.html


def test_text_question_uses_the_field_and_enter_submits() -> None:
    panel: Any = MaivnChatPanel()
    panel._session = _Session()
    panel._on_interrupt(_question("t", input_type="text"))
    composer = panel._composer
    assert composer._text.placeholder == "Type your answer..."
    composer.submit_text("  ")
    assert "Type an answer to continue." in composer._strip.html
    composer.submit_text("Focus on costs")
    assert panel._session.calls == [("t", "Focus on costs")]


def test_stopping_clears_the_question_and_restores_the_box() -> None:
    panel: Any = MaivnChatPanel()
    panel._session = _Session()
    panel._on_interrupt(_question("old", input_type="boolean"))
    panel._composer.stop_run()
    assert panel._composer.question is None and not panel._prompts
    assert panel._composer._send.text == "Send"


def test_safe_validation_feedback_keeps_the_question_pending() -> None:
    from maivn_anvil_connector.interrupts import InvalidInterruptAnswer

    panel: Any = MaivnChatPanel()
    panel._session = _Session()

    def reject(interrupt_id: str, response: str) -> None:
        raise InvalidInterruptAnswer("Invalid interrupt answer. Choose a number no greater than 3.")

    panel._session.submit_interrupt = reject
    panel._on_interrupt(_question("bounded", input_type="integer"))
    panel._on_answer(value="4")

    assert panel._composer.question["interrupt_id"] == "bounded"
    assert "Choose a number no greater than 3." in panel._composer._strip.html
    assert not panel._composer._answering


def test_answer_after_cancel_leaves_a_settled_partial_and_never_records_the_answer() -> None:
    panel: Any = MaivnChatPanel(demo=True, example="question_text")
    panel.send_message("Go")
    panel._on_chunk(MaivnEvent(1, "assistant_chunk", "Starting", None, {}))
    panel._on_tick()
    assert "Starting" in panel._transcript.html
    assert "maivn-msg-streaming" not in panel._transcript.html

    def stop_while_sending(**kwargs):
        panel.cancel()
        raise RuntimeError("failed after stop")

    panel._session.submit_interrupt = stop_while_sending
    panel._on_answer(value="late answer")

    assert not panel.busy and panel._composer.question is None
    assert "Starting" in panel._transcript.html
    assert "Response sent" not in panel._transcript.html
    assert "Could not send your answer" not in panel._composer._strip.html
