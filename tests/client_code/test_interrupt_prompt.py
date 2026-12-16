from __future__ import annotations

from typing import Any

from maivn_anvil_connector.components.InterruptPrompt import InterruptPrompt


def test_text_response_rejects_blank_and_accepts_entered_value():
    prompt: Any = InterruptPrompt(spec={"input_type": "text", "prompt": "What next?"})
    answers = []
    prompt.raise_event = lambda event, value, answers=answers: (
        answers.append(value) if event == "x-answer" else None
    )
    prompt._input.text = "  "
    prompt._answer()
    assert prompt._error.visible and answers == []
    prompt._input.text = "Continue"
    prompt._answer()
    assert answers == ["Continue"]


def test_choices_and_boolean_require_selection_and_preserve_wire_values():
    for spec, selected, expected in [
        ({"input_type": "choice", "choices": ["A", "B"]}, 1, "B"),
        ({"input_type": "boolean"}, 0, "yes"),
        ({"input_type": "boolean"}, 1, "no"),
    ]:
        prompt: Any = InterruptPrompt(spec=spec)
        answers = []
        prompt.raise_event = lambda event, value, answers=answers: (
            answers.append(value) if event == "x-answer" else None
        )
        prompt._answer()
        assert prompt._error.visible and answers == []
        prompt._options[selected][0].selected = True
        prompt._answer()
        assert answers == [expected]
        prompt.set_submitting(True)
        prompt._answer()
        assert answers == [expected]
