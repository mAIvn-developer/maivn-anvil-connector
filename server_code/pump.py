"""SDK stream bridge. Anvil-runtime-safe (no annotations)."""

import asyncio
from collections.abc import Mapping

from .interrupt_shape import describe_interrupt
from .run_errors import explain

# Public display metadata only. Unknown payload keys, tool I/O, retrieved memory,
# resource text, routing rationale and internal prompts never cross this boundary.
_DISPLAY_FIELDS = (
    "tool_name",
    "tool_id",
    "tool_type",
    "agent_name",
    "swarm_name",
    "status",
    "name",
    "scope_id",
    "scope_name",
    "scope_type",
    "assistant_id",
    "message_id",
    "status_id",
    "assignment_id",
    "action_id",
    "action_type",
    "action_name",
    "target_id",
    "target_name",
    "target_type",
    "stage",
    "duration_ms",
    "elapsed_ms",
    "latency_ms",
    "progress",
    "count",
    "total",
    "completed_count",
    "artifact_id",
    "logical_output_id",
    "revision",
    "reservation_id",
    "reservation_state",
    "artifact_state",
    "delivery_id",
    "delivery_state",
    "deletion_id",
    "deletion_state",
    "intent_id",
    "correlation_id",
    "custody",
)
_METRIC_FIELDS = (
    "count",
    "hits",
    "masked",
    "total",
    "retrieved_count",
    "indexed_count",
    "record_count",
    "records_count",
    "matched_count",
    "redacted_count",
    "token_count",
    "duration_ms",
    "elapsed_ms",
    "reevaluate_count",
    "collected_count",
    "completed",
    "enabled",
)
_SOURCE_FIELDS = (
    "event_id",
    "ordinal",
    "type",
    "session_id",
    "scenario_id",
    "trigger_id",
    "root_event_id",
    "parent_session_id",
    "parent_trigger_id",
    "trigger_chain_depth",
    "parent_assignment_uuid",
    "job_depth",
    "job_index",
    "actor",
    "mode",
    "correlation_id",
    "trace_id",
    "latency_ms",
    "ts",
)
_enrichment_phases = None
_USAGE_FIELDS = (
    "total_tokens",
    "input_tokens",
    "output_tokens",
    "reasoning_tokens",
    "cache_read_tokens",
    "cache_creation_tokens",
)


def run_stream_to_writer(
    *,
    session_id,
    raw_stream,
    writer,
    default_agent_name=None,
    on_event=None,
):
    """Persist safe SDK EventBridge packets on the calling Anvil server thread."""
    loop = asyncio.new_event_loop()
    try:
        return _run_stream(session_id, raw_stream, writer, default_agent_name, on_event, loop)
    finally:
        loop.close()


def _run_stream(session_id, raw_stream, writer, default_agent_name, on_event, loop):
    from maivn.events import EventBridge

    # The Data Table is the durable history/queue. Drain every packet immediately
    # so the SDK bridge does not accumulate an unbounded second copy of the run.
    bridge = EventBridge(
        session_id,
        audience="frontend_safe",
        max_history=1,
        schema_validation="off",
        dedupe_interrupts=False,
    )
    root_session_id = None
    route_state = {"replace_next_chunk": False, "terminal": False}
    first_text = True
    for raw in raw_stream:
        event = _event_from_stream(raw)
        if root_session_id is None:
            root_session_id = event.session_id
        is_root = event.session_id == root_session_id
        if on_event is not None and (
            is_root or event.type in ("interrupt_required", "interrupt_request")
        ):
            if on_event(event) is False:
                writer.flush()
                continue
        kind, data = _project_event(event.type, event.payload)
        kind, data = _route_event(kind, data, is_root, default_agent_name, route_state)
        packet = _emit_packet(bridge, loop, event, kind, data, is_root)
        writer.write(kind, packet)
        if kind == "assistant_chunk" and data.get("text") and first_text:
            first_text = False
            writer.flush()
        elif kind == "interrupt_required":
            writer.flush()
    writer.flush()
    bridge.close()
    return route_state["terminal"]


def _route_event(kind, data, is_root, default_agent_name, state):
    """Decide how a projected event is shown: root answer, or delegated activity."""
    if is_root and data.get("phase") == "reevaluate_accrued":
        state["replace_next_chunk"] = True
    if is_root and kind == "assistant_chunk" and state["replace_next_chunk"]:
        data["replace_content"] = True
        state["replace_next_chunk"] = False
    if default_agent_name and "agent_name" not in data:
        data["agent_name"] = default_agent_name
    if not is_root and kind in ("assistant_chunk", "assistant_update"):
        # Delegated prose belongs to its own agent, not the root answer.
        kind, data = "agent_activity", {"label": "Agent activity"}
    if kind in ("final", "error"):
        if is_root:
            state["terminal"] = True
        else:
            kind = "agent_" + kind
            data = {"label": "Agent completed" if kind == "agent_final" else "Agent failed"}
    return kind, data


def _emit_packet(bridge, loop, event, kind, data, is_root):
    """Build the SDK packet for one projected event, plus our source metadata."""
    if "enrichment" in data:
        # The SDK's generic emit normalizer predates reevaluate metrics;
        # the public typed emitter preserves the complete safe descriptor.
        memory = data.get("memory")
        redaction = data.get("redaction")
        reevaluate = data.get("reevaluate")
        emission = bridge.emit_enrichment(
            phase=data["phase"],
            message=data["message"],
            scope_id=data.get("scope_id"),
            scope_name=data.get("scope_name"),
            scope_type=data.get("scope_type"),
            memory=memory if isinstance(memory, dict) else None,
            redaction=redaction if isinstance(redaction, dict) else None,
            reevaluate=reevaluate if isinstance(reevaluate, dict) else None,
        )
    else:
        # Our projections intentionally omit private fields required by some
        # legacy AppEvent schemas; canonical Event input is already validated.
        emission = bridge.emit(kind, dict(data))
    # Only SDK packet creation enters an async task. Consuming the source
    # here keeps Anvil's ContextVar tokens valid even on early close/error.
    loop.run_until_complete(emission)
    packet = bridge.stream_queue_get_nowait().to_dict()
    packet_data = packet["data"]
    # Typed SDK emitters own descriptors; retain our additional scalar
    # display metadata, which the SDK's older emitter may not yet know.
    if isinstance(packet_data, dict):
        for key in (*_DISPLAY_FIELDS, "label"):
            if key in data:
                packet_data.setdefault(key, data[key])
    packet.update(id=event.event_id, timestamp=event.ts)
    packet["source"] = {key: getattr(event, key) for key in _SOURCE_FIELDS}
    packet["source"]["is_root"] = is_root
    return packet


def _project_event(kind, data):
    """Only intended user output and display metadata may enter Anvil tables.

    Tool inputs/results and internal event payloads remain server-side. Model
    output and structured results are application output, not automatic PII
    redaction; consumers must enforce their own data-access policy.
    """
    return _PROJECTORS.get(kind, _project_generic)(kind, data)


def _project_chunk(kind, data):
    projected = dict()
    projected["text"] = str(data.get("content_delta") or "")
    projected.update(_display_fields(data, ("message_id", "assistant_id", "replace_content")))
    projected.update(_private_count(data))
    return "assistant_chunk", projected


def _project_update(kind, data):
    # Legacy cumulative update packets are rendered as replacements.
    return "assistant_update", {"text": str(data.get("streaming_content") or "")}


def _project_final(kind, data):
    message = data.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    result = dict()
    result["response"] = str(content or data.get("response") or data.get("text") or "")
    if "result" in data:
        result["result"] = data["result"]
    # The SDK reports a run's usage on the event or inside its output.
    output = data.get("output") if isinstance(data.get("output"), Mapping) else {}
    usage = data.get("token_usage") or output.get("token_usage")
    if isinstance(usage, Mapping):
        # Counts only; the SDK keeps cost out of its public usage model.
        counts = {
            key: usage[key]
            for key in _USAGE_FIELDS
            if isinstance(usage.get(key), int) and not isinstance(usage.get(key), bool)
        }
        if counts:
            result["token_usage"] = counts
    if isinstance(data.get("duration_ms"), (int, float)):
        result["duration_ms"] = data["duration_ms"]
    result.update(_private_count(data))
    return kind, result


def _project_error(kind, data):
    details = data.get("details") if isinstance(data.get("details"), Mapping) else {}
    error = data.get("error") if isinstance(data.get("error"), Mapping) else {}
    code = (
        data.get("error_code") or details.get("error_code") or error.get("code") or data.get("code")
    )
    return kind, explain(code)


def _project_artifact(kind, data):
    # Opaque identifiers only. The download endpoint looks the file up again.
    projected = {"label": "File ready"}
    projected.update(_display_fields(data, ("artifact_id", "revision", "custody")))
    return kind, projected


def _project_interrupt(kind, data):
    spec = data.get("interrupt") if isinstance(data.get("interrupt"), dict) else data
    if data.get("is_private") is True:
        spec = dict(spec, is_private=True)
    return "interrupt_required", describe_interrupt(spec)


def _project_generic(kind, data):
    projected = {"label": kind.replace("_", " ").replace(".", " ").capitalize()}
    projected.update(_display_fields(data, _DISPLAY_FIELDS))
    for descriptor, fields in (
        ("scope", ("id", "name", "type")),
        ("tool", ("id", "name", "type", "status")),
        ("assignment", ("id", "agent_name", "status", "swarm_name")),
        (
            "hook",
            ("name", "stage", "status", "target_type", "target_id", "target_name", "elapsed_ms"),
        ),
    ):
        nested = data.get(descriptor)
        if isinstance(nested, Mapping):
            projected[descriptor] = _display_fields(nested, fields)
    if kind in ("status_message", "progress_update"):
        projected.update(_display_fields(data, ("message", "text")))
    if kind == "task_list_updated" and isinstance(data.get("items"), list):
        # The plan the person sees in Studio: each step's title and status, nothing else.
        projected["items"] = [
            {
                key: str(item[key])[:200]
                for key in ("id", "title", "status")
                if isinstance(item.get(key), (str, int))
            }
            for item in data["items"][:50]
            if isinstance(item, Mapping)
        ]
    if kind == "enrichment" or kind in _phase_names():
        nested = data.get("enrichment")
        enrichment = nested if isinstance(nested, Mapping) else data
        phase = enrichment.get("phase") or data.get("phase") or kind
        message = enrichment.get("message") or data.get("message") or projected["label"]
        summary = dict()
        summary.update(phase=str(phase), message=str(message))
        for section in ("memory", "redaction", "reevaluate"):
            metrics = enrichment.get(section) or data.get(section)
            if isinstance(metrics, Mapping):
                safe = {
                    key: metrics[key]
                    for key in _METRIC_FIELDS
                    if isinstance(metrics.get(key), (int, float, bool))
                }
                if section == "reevaluate":
                    safe.update(_display_fields(metrics, ("source", "trigger_tool", "target_tool")))
                if safe:
                    summary[section] = safe
        projected.update(summary)
        projected["enrichment"] = summary
    return kind, projected


_PROJECTORS = {
    "status_message_chunk": _project_chunk,
    "update": _project_update,
    "final": _project_final,
    "error": _project_error,
    "artifact.available": _project_artifact,
    "interrupt_required": _project_interrupt,
    "interrupt_request": _project_interrupt,
}


def _private_count(data):
    """How many private values were restored into the reply; never the values."""
    spans = data.get("private_value_restorations")
    return {"private_values": len(spans)} if isinstance(spans, list) and spans else {}


def _display_fields(data, fields):
    return {key: data[key] for key in fields if isinstance(data.get(key), (str, int, float, bool))}


def _phase_names():
    global _enrichment_phases
    if _enrichment_phases is None:
        from maivn.events import load_taxonomy

        groups = load_taxonomy()["internal"]["enrichment_phases"]
        _enrichment_phases = frozenset(phase for phases in groups.values() for phase in phases)
    return _enrichment_phases


def _event_from_stream(raw):
    from maivn.events import Event, StreamEvent

    if isinstance(raw, StreamEvent):
        return raw.event
    if isinstance(raw, Event):
        return raw
    if isinstance(raw, dict):
        return Event.model_validate(raw)
    data = getattr(raw, "data", None)
    if isinstance(data, dict):
        return Event.model_validate(data)
    message = "mAIvn stream yielded an unsupported event object"
    raise TypeError(message)
