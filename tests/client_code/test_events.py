from __future__ import annotations

from maivn_anvil_connector.events import is_terminal, parse_row


def test_parse_assistant_chunk() -> None:
    ev = parse_row({"seq": 3, "kind": "assistant_chunk", "payload": {"data": {"text": "hi"}}})
    assert ev.seq == 3
    assert ev.kind == "assistant_chunk"
    assert ev.text == "hi"


def test_parse_final_carries_result() -> None:
    ev = parse_row(
        {"seq": 9, "kind": "final", "payload": {"data": {"response": "done", "result": {"x": 1}}}}
    )
    assert ev.kind == "final"
    assert ev.text == "done"
    assert ev.result == {"x": 1}


def test_is_terminal() -> None:
    assert is_terminal("final")
    assert is_terminal("error")
    assert not is_terminal("assistant_chunk")


def test_parse_exposes_typed_safe_event_metadata_and_enrichment() -> None:
    event = parse_row(
        {
            "seq": 2,
            "kind": "memory_retrieved",
            "payload": {
                "id": "evt-2",
                "timestamp": "2026-11-03T12:00:00Z",
                "source": {
                    "type": "memory_retrieved",
                    "session_id": "child-1",
                    "actor": "agent:research",
                    "is_root": False,
                },
                "data": {
                    "label": "Memory retrieved",
                    "phase": "memory_retrieved",
                    "scope": {"id": "agent-1"},
                    "enrichment": {"phase": "memory_retrieved", "memory": {"hits": 3}},
                },
            },
        }
    )
    assert event.event_id == "evt-2"
    assert event.timestamp == "2026-11-03T12:00:00Z"
    assert event.source_type == "memory_retrieved"
    assert event.session_id == "child-1"
    assert event.actor == "agent:research"
    assert not event.is_root
    assert event.scope == {"id": "agent-1"}
    assert event.enrichment["memory"] == {"hits": 3}
    assert event.data["label"] == "Memory retrieved"


def test_old_rows_have_safe_defaults_and_replacement_flag() -> None:
    event = parse_row(
        {
            "seq": 1,
            "kind": "assistant_chunk",
            "payload": {
                "data": {"text": "new", "replace_content": True},
            },
        }
    )
    assert event.source_type == "assistant_chunk"
    assert event.is_root
    assert event.enrichment == {}
    assert event.replace_content
