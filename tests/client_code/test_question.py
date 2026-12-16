from __future__ import annotations

import json

from maivn_anvil_connector.question import Question


def test_approval_rows_say_approve_and_deny() -> None:
    q = Question({"control": "boolean", "kind": "tool_approval", "prompt": "Run it?"})
    html = q.render()
    assert "Approval needed" in html and "Approve" in html and "Deny" in html
    assert q.answer() == (None, "Choose an answer.")
    q.choose(1)
    assert q.answer() == ("no", None)


def test_choice_shows_descriptions_and_accepts_other() -> None:
    q = Question(
        {
            "control": "choice",
            "header": "Format",
            "explanation": "Pick one.",
            "prompt_source": "agent_generated",
            "allow_other": True,
            "options": [{"label": "Short", "description": "One page", "value": "short"}],
        }
    )
    html = q.render()
    assert "One page" in html and "Agent generated" in html and "Pick one." in html
    assert "Other: type your own answer" in html
    q.choose(0)
    assert q.answer() == ("short", None)
    q.choose(1)  # The Other row.
    q.set_other("A table")
    assert q.answer() == ("A table", None)


def test_multi_select_sends_a_json_list() -> None:
    q = Question(
        {
            "control": "multi",
            "options": [{"label": "A", "value": "a"}, {"label": "B", "value": "b"}],
        }
    )
    assert 'role="checkbox"' in q.render()
    assert q.answer()[1] == "Choose at least one answer."
    q.choose(1)
    q.choose(0)
    assert json.loads(str(q.answer()[0])) == ["a", "b"]
    q.choose(0)
    assert json.loads(str(q.answer()[0])) == ["b"]


def test_form_types_values_and_requires_fields() -> None:
    q = Question(
        {
            "control": "form",
            "fields": [
                {"name": "city", "label": "City", "type": "string", "required": True},
                {"name": "nights", "label": "Nights", "type": "integer"},
                {"name": "breakfast", "label": "Breakfast", "type": "boolean"},
                {"name": "plan", "label": "Plan", "type": "choice", "choices": ["basic"]},
            ],
        }
    )
    html = q.render()
    assert 'type="number"' in html and "<select" in html and 'type="checkbox"' in html
    assert not q.ready()
    assert q.answer() == (None, "City is required.")
    q.set_field("city", "Oslo")
    q.set_field("nights", "x")
    assert q.answer() == (None, "Nights must be a number.")
    q.set_field("nights", "3")
    q.set_field("breakfast", "true")
    assert json.loads(str(q.answer()[0])) == {"city": "Oslo", "nights": 3, "breakfast": True}


def test_numbers_json_and_private_answers() -> None:
    q = Question({"control": "integer", "minimum": 1, "maximum": 5})
    assert q.uses_text_field and q.placeholder() == "Enter a whole number..."
    assert q.answer("9") == (None, "Enter a number from 1 to 5.")
    assert q.answer("2.5") == (None, "Enter a whole number.")
    assert q.answer("3") == ("3", None)
    assert str(Question({"control": "json"}).answer("{bad")[1]).startswith("Enter valid JSON")
    secret = Question({"input_type": "text", "is_private": True})
    assert secret.control == "secret" and 'type="password"' in secret.render()
    secret.set_secret("hunter2")
    assert secret.answer() == ("hunter2", None)
    assert "hunter2" in secret.render()  # Only inside the masked input's value.


def test_markup_is_escaped() -> None:
    html = Question(
        {"control": "choice", "prompt": "<b>", "options": [{"label": "<i>", "value": "x"}]}
    ).render()
    assert "<b>" not in html and "<i>" not in html


def test_number_limits_name_only_the_limits_that_are_set() -> None:
    low = Question({"control": "number", "prompt": "How many?", "minimum": 1})
    assert low.answer("0") == (None, "Enter a number of at least 1.")
    high = Question({"control": "number", "prompt": "How many?", "maximum": 5})
    assert high.answer("9") == (None, "Enter a number of at most 5.")
    both = Question({"control": "integer", "prompt": "How many?", "minimum": 1, "maximum": 5})
    assert both.answer("9") == (None, "Enter a number from 1 to 5.")


def test_choice_form_uses_typed_values_including_zero_and_false() -> None:
    question = Question(
        {
            "control": "form",
            "fields": [
                {"name": "count", "type": "choice", "required": True, "choices": [0, 1]},
                {"name": "enabled", "type": "choice", "required": True, "choices": [False, True]},
            ],
        }
    )
    assert not question.ready()
    question.set_field("count", 0)
    question.set_field("enabled", False)
    assert question.ready()
    assert question.answer() == ('{"count": 0, "enabled": false}', None)
    html = question.render()
    assert 'value="0" selected' in html
    assert 'value="false" selected' in html
    assert "JSON.parse(this.value)" in html
