from __future__ import annotations

from typing import Any

from maivn import StreamEvent
from maivn_anvil_connector import pump


class _RecordingWriter:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []
        self.flushed = False

    def write(self, kind: str, payload: dict[str, Any]) -> None:
        self.events.append((kind, payload))

    def flush(self) -> None:
        self.flushed = True


def _stream_event(
    position: int, kind: str, payload: dict[str, Any], correlation_id: str | None = None
) -> StreamEvent:
    return StreamEvent(
        position=position,
        event_type=kind,
        data={
            "event_id": f"evt-{position}",
            "ordinal": f"ord-{position}",
            "type": kind,
            "session_id": "s1",
            "root_event_id": "evt-root",
            "trigger_chain_depth": 0,
            "job_depth": 0,
            "job_index": 0,
            "actor": "agent:demo",
            "mode": "hosted",
            "payload": payload,
            "ts": "2026-07-04T12:00:00Z",
            **({"correlation_id": correlation_id} if correlation_id else {}),
        },
    )


def _final_stream() -> list[StreamEvent]:
    return [_stream_event(1, "final", {"response": "Hello"})]


def test_final_event_is_written_and_flushed() -> None:
    writer = _RecordingWriter()
    pump.run_stream_to_writer(
        session_id="s1", raw_stream=_final_stream(), writer=writer, default_agent_name="demo"
    )
    assert "final" in [k for k, _ in writer.events]
    assert writer.flushed is True


def test_pump_wraps_canonical_event_payload_for_client_rows() -> None:
    writer = _RecordingWriter()

    pump.run_stream_to_writer(session_id="s1", raw_stream=_final_stream(), writer=writer)

    assert len(writer.events) == 1
    kind, packet = writer.events[0]
    assert kind == "final"
    assert packet["data"]["response"] == "Hello"
    assert packet["data"]["contract_version"] == "v1"
    assert packet["id"] == "evt-1"
    assert packet["source"]["type"] == "final"


def test_current_sdk_deltas_and_final_message_reach_chat() -> None:
    writer = _RecordingWriter()
    pump.run_stream_to_writer(
        session_id="s1",
        raw_stream=[
            _stream_event(1, "status_message_chunk", {"content_delta": "Hello"}),
            _stream_event(2, "final", {"message": {"role": "assistant", "content": "Hello"}}),
        ],
        writer=writer,
    )
    assert writer.events[0][0] == "assistant_chunk"
    assert writer.events[0][1]["data"]["text"] == "Hello"
    assert writer.events[1][1]["data"]["response"] == "Hello"


def test_stream_boundary_hides_internal_payloads_and_errors() -> None:
    writer = _RecordingWriter()
    pump.run_stream_to_writer(
        session_id="s1",
        raw_stream=[
            _stream_event(
                1, "tool_event", {"tool_name": "lookup", "arguments": {"token": "SECRET"}}
            ),
            _stream_event(2, "planning", {"private": "SECRET"}),
            _stream_event(3, "error", {"message": "Bearer SECRET"}),
        ],
        writer=writer,
    )
    assert "SECRET" not in repr(writer.events)
    assert writer.events[0][1]["data"]["tool_name"] == "lookup"


def test_chunks_are_flushed_before_stream_completes() -> None:
    writer = _RecordingWriter()

    def stream():
        yield _stream_event(1, "status_message_chunk", {"content_delta": "First"})
        assert writer.flushed
        yield _stream_event(2, "final", {"response": "First"})

    assert pump.run_stream_to_writer(session_id="s1", raw_stream=stream(), writer=writer)


def test_nested_final_does_not_finish_root_run() -> None:
    writer = _RecordingWriter()
    child = _stream_event(2, "final", {"response": "child"})
    child = child.model_copy(update={"data": {**child.data, "session_id": "child-session"}})
    observed = []
    assert pump.run_stream_to_writer(
        session_id="s1",
        writer=writer,
        on_event=observed.append,
        raw_stream=[
            _stream_event(1, "status_message", {}),
            child,
            _stream_event(3, "final", {"response": "root"}),
        ],
    )
    assert [kind for kind, _ in writer.events] == ["status_message", "agent_final", "final"]
    assert len(observed) == 2


def test_delegated_prose_is_not_concatenated_into_root_answer() -> None:
    writer = _RecordingWriter()
    child = _stream_event(
        2,
        "status_message_chunk",
        {"content_delta": "Research notes", "trace_public_response": True},
    )
    child = child.model_copy(update={"data": {**child.data, "session_id": "child-session"}})
    pump.run_stream_to_writer(
        session_id="s1",
        writer=writer,
        raw_stream=[
            _stream_event(1, "status_message", {}),
            child,
            _stream_event(3, "final", {"response": "Final answer"}),
        ],
    )
    assert not any(kind == "assistant_chunk" for kind, _ in writer.events)
    assert "Research notes" not in repr(writer.events)
    assert writer.events[-1][1]["data"]["response"] == "Final answer"


def test_canonical_checkpoint_projects_answer_controls_without_private_metadata() -> None:
    kind, data = pump._project_event(
        "interrupt_request",
        {
            "checkpoint_id": "checkpoint-1",
            "kind": "tool_approval",
            "question": "Allow?",
            "response_schema": {"type": "boolean"},
            "arguments": {"token": "SECRET"},
        },
    )
    assert kind == "interrupt_required"
    assert data == {
        "interrupt_id": "checkpoint-1",
        "kind": "tool_approval",
        "prompt": "Allow?",
        "input_type": "boolean",
        "control": "boolean",
        "required": True,
    }
    _, options = pump._project_event(
        "interrupt_request",
        {
            "checkpoint_id": "checkpoint-2",
            "question": "Choose a colour",
            "response_schema": {"type": "string", "enum": ["red", "blue"]},
        },
    )
    assert options["input_type"] == "select"
    assert options["choices"] == ["red", "blue"]


def test_enrichment_keeps_safe_metrics_and_canonical_lineage() -> None:
    writer = _RecordingWriter()
    event = _stream_event(
        1,
        "enrichment",
        {
            "phase": "memory_retrieved",
            "message": "Memory ready",
            "scope_id": "agent-1",
            "memory": {"hits": 3, "records": [{"content": "SECRET"}], "query": "SECRET"},
            "redaction": {"count": 2, "added_private_data": {"email": "SECRET"}},
            "reevaluate": {"reevaluate_count": 1, "trigger_tool": "lookup", "prompt": "SECRET"},
            "private_data_injected": {"key": "SECRET"},
        },
    )
    pump.run_stream_to_writer(session_id="s1", raw_stream=[event], writer=writer)
    kind, packet = writer.events[0]
    assert kind == "enrichment"
    assert packet["data"]["enrichment"]["phase"] == "memory_retrieved"
    assert packet["data"]["enrichment"]["memory"] == {"hits": 3}
    assert packet["data"]["enrichment"]["reevaluate"]["reevaluate_count"] == 1
    assert packet["source"]["event_id"] == "evt-1"
    assert packet["source"]["session_id"] == "s1"
    assert packet["source"]["actor"] == "agent:demo"
    assert packet["timestamp"] == "2026-07-04T12:00:00Z"
    assert "SECRET" not in repr(writer.events)


def test_all_canonical_event_families_have_nonempty_safe_projection() -> None:
    from maivn.events import Event

    for kind in Event.model_json_schema()["properties"]["type"]["enum"]:
        _, data = pump._project_event(
            kind, {"arguments": {"token": "SECRET"}, "reasoning": "SECRET", "records": ["SECRET"]}
        )
        assert data, kind
        assert "SECRET" not in repr(data), kind


def test_tool_hook_and_phase_metadata_survive_without_tool_outputs() -> None:
    for kind, payload, expected in (
        (
            "system_tool_chunk",
            {"tool_id": "call-1", "progress": 0.5, "text": "SECRET"},
            {"tool_id": "call-1", "progress": 0.5},
        ),
        (
            "hook_fired",
            {
                "name": "audit",
                "stage": "after",
                "target_id": "call-1",
                "status": "completed",
                "elapsed_ms": 12,
                "error": "SECRET",
            },
            {"name": "audit", "stage": "after", "target_id": "call-1", "elapsed_ms": 12},
        ),
        (
            "memory_indexed",
            {"scope_id": "agent-1", "count": 2, "content": "SECRET"},
            {"scope_id": "agent-1", "count": 2, "phase": "memory_indexed"},
        ),
    ):
        _, data = pump._project_event(kind, payload)
        for key, value in expected.items():
            assert data[key] == value
        assert "SECRET" not in repr(data)


def test_real_bridge_serialization_redacts_private_values_in_final_result() -> None:
    from maivn import PrivateData

    writer = _RecordingWriter()
    # Final structured output remains application output; PrivateData wrappers
    # still must pass through the SDK UIEvent boundary rather than model_dump.
    event = _stream_event(1, "final", {"response": "done"})
    canonical = event.event.model_copy(
        update={
            "payload": {
                "response": "done",
                "result": {"value": PrivateData(value="SECRET")},
            }
        }
    )
    pump.run_stream_to_writer(session_id="s1", raw_stream=[canonical], writer=writer)
    assert "SECRET" not in repr(writer.events)
    assert not isinstance(writer.events[0][1]["data"]["result"]["value"], PrivateData)


def test_reevaluate_restarts_the_next_root_chunk() -> None:
    writer = _RecordingWriter()
    pump.run_stream_to_writer(
        session_id="s1",
        writer=writer,
        raw_stream=[
            _stream_event(1, "status_message_chunk", {"content_delta": "Old"}),
            _stream_event(2, "reevaluate_accrued", {"reevaluate": {"reevaluate_count": 1}}),
            _stream_event(3, "status_message_chunk", {"content_delta": "New"}),
            _stream_event(4, "status_message_chunk", {"content_delta": " answer"}),
        ],
    )
    assert writer.events[2][1]["data"]["replace_content"] is True
    assert not writer.events[3][1]["data"].get("replace_content")


def test_private_interrupt_marker_survives_real_bridge() -> None:
    writer = _RecordingWriter()
    pump.run_stream_to_writer(
        session_id="s1",
        writer=writer,
        raw_stream=[
            _stream_event(
                1,
                "interrupt_required",
                {
                    "interrupt": {
                        "checkpoint_id": "cp-1",
                        "kind": "tool_argument",
                        "question": "Account number",
                        "response_schema": {"type": "string"},
                        "is_private": True,
                        "private_data": {"value": "SECRET"},
                    }
                },
            ),
        ],
    )
    assert writer.events[0][1]["data"]["is_private"] is True
    assert "SECRET" not in repr(writer.events)


def test_every_canonical_type_reaches_a_portable_real_bridge_packet() -> None:
    import json
    from typing import get_args

    from maivn.events import Event
    from maivn_contracts.artifacts import ArtifactLifecycleEventPayload

    artifact_payloads = {}
    for model in get_args(get_args(ArtifactLifecycleEventPayload)[0]):
        schema = model.model_json_schema()
        payload = {}
        for field in schema["required"]:
            spec = schema["properties"][field]
            if "const" in spec:
                payload[field] = spec["const"]
            elif "enum" in spec:
                payload[field] = spec["enum"][0]
            elif field == "error":
                payload[field] = {
                    "code": "artifact_validation_failed",
                    "error_class": "validation",
                    "retryable": False,
                }
            else:
                payload[field] = 1 if spec.get("type") == "integer" else "fixture-id"
        validated = model.model_validate(payload).model_dump(mode="json")
        artifact_payloads[validated["event_type"]] = validated

    artifact_payloads["task_list_updated"] = {
        "items": [{"id": "task-1", "title": "Draft the reply", "status": "pending"}]
    }
    kinds = Event.model_json_schema()["properties"]["type"]["enum"]
    writer = _RecordingWriter()
    pump.run_stream_to_writer(
        session_id="s1",
        writer=writer,
        raw_stream=[
            _stream_event(
                index,
                kind,
                artifact_payloads.get(
                    kind,
                    {
                        "arguments": {"token": "SECRET"},
                        "reasoning": "SECRET",
                        "records": ["SECRET"],
                    },
                ),
                # A task list update must carry a snapshot and a root tool call.
                correlation_id="call-1" if kind == "task_list_updated" else None,
            )
            for index, kind in enumerate(kinds, 1)
        ],
    )
    assert [packet["source"]["type"] for _, packet in writer.events] == kinds
    assert "SECRET" not in json.dumps(writer.events, allow_nan=False)


def test_early_abort_keeps_source_iterator_cleanup_in_its_original_context() -> None:
    from contextlib import closing
    from contextvars import ContextVar

    import pytest

    marker = ContextVar("stream-owner")

    def source():
        token = marker.set("active")
        try:
            yield _stream_event(1, "status_message", {"message": "Working"})
            yield object()
        finally:
            marker.reset(token)

    with closing(source()) as stream:
        with pytest.raises(TypeError, match="unsupported event object"):
            pump.run_stream_to_writer(session_id="s1", writer=_RecordingWriter(), raw_stream=stream)
    assert marker.get(None) is None
