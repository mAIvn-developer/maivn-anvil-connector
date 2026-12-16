from __future__ import annotations

from maivn_anvil_connector.interrupt_shape import describe_interrupt


def test_nullable_union_uses_the_json_editor():
    schema = {"type": "object", "properties": {"age": {"type": ["integer", "null"]}}}
    assert describe_interrupt({}, schema)["control"] == "json"


def test_agent_followup_keeps_options_descriptions_and_allows_other() -> None:
    shape = describe_interrupt(
        {
            "checkpoint_id": "c1",
            "kind": "agent_followup",
            "prompt_source": "agent_generated",
            "header": "Report format",
            "question": "How detailed should it be?",
            "explanation": "Longer reports take more time.",
            "options": [
                {"label": "Short", "description": "One page", "value": "short"},
                {"label": "Full", "description": "Every finding"},
            ],
            "response_schema": {"type": "string"},
        }
    )
    assert shape["control"] == "choice" and shape["allow_other"] is True
    assert shape["options"][0] == {"label": "Short", "description": "One page", "value": "short"}
    assert shape["options"][1]["value"] == "Full"
    assert shape["header"] == "Report format"
    assert shape["explanation"] == "Longer reports take more time."
    assert shape["prompt_source"] == "agent_generated"


def test_schema_enums_close_the_list_and_arrays_are_multi_select() -> None:
    closed = describe_interrupt(
        {"checkpoint_id": "c", "response_schema": {"type": "string", "enum": ["a", "b"]}}
    )
    assert closed["control"] == "choice" and closed["allow_other"] is False
    multi = describe_interrupt(
        {
            "checkpoint_id": "m",
            "response_schema": {"type": "array", "items": {"type": "string", "enum": ["x", "y"]}},
        }
    )
    assert multi["control"] == "multi" and multi["choices"] == ["x", "y"]


def test_flat_object_schema_becomes_a_form_and_nested_falls_back_to_json() -> None:
    form = describe_interrupt(
        {
            "checkpoint_id": "f",
            "response_schema": {
                "type": "object",
                "required": ["city"],
                "properties": {
                    "city": {"type": "string", "title": "City"},
                    "nights": {"type": "integer", "description": "How many nights"},
                    "plan": {"type": "string", "enum": ["basic", "plus"]},
                    "breakfast": {"type": "boolean"},
                },
            },
        }
    )
    assert form["control"] == "form"
    assert [f["type"] for f in form["fields"]] == ["string", "integer", "choice", "boolean"]
    assert form["fields"][0]["required"] is True and form["fields"][1]["label"] == "Nights"
    nested = describe_interrupt(
        {
            "checkpoint_id": "n",
            "response_schema": {"type": "object", "properties": {"a": {"type": "object"}}},
        }
    )
    assert nested["control"] == "json"


def test_numbers_privacy_and_unknown_fields_stay_out() -> None:
    shape = describe_interrupt(
        {
            "checkpoint_id": "p",
            "is_private": True,
            "arguments": {"token": "SECRET"},
            "response_schema": {"type": "integer", "minimum": 1, "maximum": 9},
        }
    )
    assert shape["control"] == "integer" and shape["minimum"] == 1 and shape["maximum"] == 9
    assert shape["is_private"] is True
    assert "SECRET" not in repr(shape)
