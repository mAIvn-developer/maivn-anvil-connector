"""Background agent runner. Anvil-runtime-safe (no annotations)."""

import time
from contextlib import closing

import anvil.server

from . import config, interrupts, limits, registry, server_context, tables
from .run_errors import explain
from .events_writer import EventsWriter
from .messages import to_sdk_messages
from .pump import run_stream_to_writer


def _prepare_request(session_id, agent_key, messages):
    # A cold SDK import may take seconds. Keep this phase free of provider
    # calls so Stop can still prevent the run from starting.
    from maivn import RunOptions

    ceiling = limits.run_ceiling(agent_key)
    spend = {} if ceiling is None else {"max_expense_usd": ceiling}
    options = RunOptions(thread_id=session_id, stream_deltas=True, **spend)
    return options, to_sdk_messages(messages)


@anvil.server.background_task
def run_agent_session(*, session_id, agent_key, messages, run_id=None):
    """Stream an agent using the public SDK API and persist ordered events."""
    try:
        prepared = _prepare_request(session_id, agent_key, messages)
    except Exception as exc:
        # Only the worker that claims this run may publish a setup failure.
        prepared = exc
    if run_id:
        try:
            if not tables.mark_worker_started(session_id, run_id):
                return
        except Exception as exc:
            _log_internal(session_id, exc)
            # Let drain reconcile the failed task. A competing invocation might
            # already be running, so never publish a terminal here.
            raise RuntimeError("Could not start the agent task") from None
    pending = []
    sdk_session_id = None
    startup_stop_ended = None

    def observe(event):
        nonlocal sdk_session_id, startup_stop_ended
        if not sdk_session_id and event.session_id:
            sdk_session_id = event.session_id
            if not tables.bind_sdk_session(session_id, sdk_session_id, run_id=run_id):
                # Stop can arrive after the request left but before we know its ID.
                remote, finished = registry.cancel_status(agent_key, sdk_session_id)
                startup_stop_ended = remote or finished
                raise RuntimeError("Session cancelled during startup")
        return _record_event(session_id, event)

    def append(*, seq, kind, payload):
        # From the root terminal event on, hold events back and write them together with
        # the finished status, so the browser never sees an answer while the session
        # still says it is running (a quick next message would be refused).
        if pending or kind in ("final", "error"):
            pending.append((kind, payload))
        else:
            tables.append_next_event(session_id, kind=kind, payload=payload, run_id=run_id)

    writer = EventsWriter(session_id, append=append)
    token = None
    status = "complete"
    try:
        if isinstance(prepared, Exception):
            raise prepared
        options, sdk_messages = prepared
        agent = registry.resolve_agent(agent_key)
        token = interrupts.set_active_session(session_id, scope=agent)
        with closing(
            server_context.stream(
                lambda: agent.stream(sdk_messages, options=options, stream_response=True),
                before_callback=writer.flush,
                flush_timeout=writer.flush_timeout,
            )
        ) as raw_stream:
            terminal = run_stream_to_writer(
                session_id=session_id,
                raw_stream=raw_stream,
                writer=writer,
                default_agent_name=getattr(agent, "name", None),
                on_event=observe,
            )
        if not terminal:
            raise RuntimeError("Agent stream ended without a terminal event")
        if pending and pending[0][0] == "error":
            status = "failed"
    except Exception as exc:  # noqa: BLE001 - sanitize errors at client boundary
        status = "failed"
        # Flush any buffered text before publishing the failure. A failed table
        # write must not replace the safe terminal error or escape into the logs.
        try:
            writer.flush()
        except Exception:
            print("[maivn-connector] partial response could not be saved")
        pending[:] = [("error", {"data": explain(_error_code(exc))})]
        _log_internal(session_id, exc)
    finally:
        if token is not None:
            interrupts.reset_active_session(token)
        try:
            tables.finish_session(session_id, status, events=pending, run_id=run_id)
        finally:
            if startup_stop_ended is not None:
                # This worker alone knows the ID. Use the same single check as Stop.
                _tally_tokens(
                    sdk_session_id,
                    agent_key,
                    [],
                    run_id=run_id,
                    attempts=1,
                    ended=startup_stop_ended,
                )
            else:
                _tally_tokens(sdk_session_id, agent_key, pending, run_id=run_id)
            if config.is_showcase():
                try:
                    tables.expire_showcase_history()
                except Exception:
                    print("[maivn-connector] showcase cleanup deferred")


@anvil.server.background_task
def maivn_settle_usage(*, run_id, agent_key, sdk_session_id, ended=False):
    # A stopped stream may never receive a provider receipt. Make one check,
    # then let later completions reconcile it instead of occupying a worker.
    _tally_tokens(sdk_session_id, agent_key, [], run_id=run_id, attempts=1, ended=ended)


_USAGE_SETTLE_TRIES = 6
_USAGE_SETTLE_WAIT = 2.0


def _tally_tokens(
    sdk_session_id, agent_key, pending, *, run_id=None, attempts=_USAGE_SETTLE_TRIES, ended=False
):
    """Use only this invocation's ID. A follow-up may already own the session."""
    usage = None
    for kind, payload in pending:
        data = payload.get("data") if isinstance(payload, dict) else None
        if kind == "final" and isinstance(data, dict):
            usage = data.get("token_usage")
            ended = True
            break
    try:
        retry = limits.record_showcase_tokens(
            agent_key,
            usage,
            fetch=lambda: _platform_usage(sdk_session_id, attempts=attempts),
            run_id=run_id,
        )
    except Exception as exc:  # noqa: BLE001 - the tally must never fail a run
        print(f"[maivn-connector] could not record demo usage: {type(exc).__name__}")
        limits.defer_usage(run_id, sdk_session_id, ended=ended)
        return
    if retry:
        # One later check per completed run, outside both the transaction and
        # the answer path. An older unsettled run must never delay a new answer.
        old_run, old_sdk = retry
        try:
            counts = _platform_usage(old_sdk, attempts=1)
            limits._settle(old_run, limits.run_tokens(counts))
        except Exception:
            limits.defer_usage(old_run, old_sdk)


def _platform_usage(sdk_session_id, *, attempts=_USAGE_SETTLE_TRIES):
    """The platform's provider-reported token counts for a run, or None.

    Read right after the run ends, the counts can still be filling in, so this waits
    (up to about ten seconds) for the platform to call them settled.
    """
    if not sdk_session_id:
        return None
    from .gateway import get_client

    client = get_client()
    usage = client.session_usage(sdk_session_id)
    for _ in range(attempts - 1):
        if getattr(usage, "settled", True):
            break
        time.sleep(_USAGE_SETTLE_WAIT)
        usage = client.session_usage(sdk_session_id)
    if usage is None or not getattr(usage, "settled", True):
        raise RuntimeError("Usage is still settling")
    return {
        name: getattr(usage, name, 0) or 0
        for name in (
            "input_tokens",
            "output_tokens",
            "cache_read_input_tokens",
            "cache_creation_input_tokens",
        )
    }


def _record_event(session_id, event):
    payload = getattr(event, "payload", None)
    if getattr(event, "type", None) != "interrupt_required" or not isinstance(payload, dict):
        return
    interrupt = payload.get("interrupt")
    if not isinstance(interrupt, dict):
        return
    interrupt_id = interrupt.get("checkpoint_id")
    kind = interrupt.get("kind")
    thread_id = interrupt.get("thread_id") or payload.get("thread_id") or session_id
    if isinstance(interrupt_id, str) and interrupt_id and isinstance(kind, str):
        agent_key = tables.read_session(session_id).get("agent_key")
        if (
            kind == "tool_argument"
            and agent_key is not None
            and registry.interrupt_mode(agent_key) == "local"
        ):
            # The SDK invokes our local handler and submits its returned answer.
            # Its canonical event may race that callback. The handler owns one
            # connector-local prompt instead of exposing two competing prompts.
            return False
        schema = interrupt.get("response_schema")
        if not isinstance(schema, dict):
            schema = {}
        tables.record_interrupt(session_id, interrupt_id, kind, thread_id, response_schema=schema)


_STATUS_CODES = {
    401: "authentication_failed",
    402: "budget_exceeded",
    403: "authorization_failed",
    408: "timeout",
    429: "rate_limited",
    504: "timeout",
}

# SDK errors raised before any API call carry no machine code; name them by type.
_EXCEPTION_CODES = {
    "VaultSetupError": "vault_setup_failed",
}


def _error_code(exc):
    """The SDK attaches a machine code to its errors; fall back to the HTTP status."""
    code = getattr(exc, "error_code", None) or getattr(exc, "code", None)
    if isinstance(code, str):
        return code
    if type(exc).__name__ in _EXCEPTION_CODES:
        return _EXCEPTION_CODES[type(exc).__name__]
    if isinstance(exc, ImportError) and (getattr(exc, "name", None) or "").startswith("maivn"):
        return "sdk_missing"
    status = getattr(exc, "status_code", None) or getattr(exc, "status", None)
    if isinstance(status, int):
        return _STATUS_CODES.get(status, "service_unavailable" if status >= 500 else None)
    if isinstance(exc, TimeoutError):
        return "timeout"
    return None


def _log_internal(session_id, exc):
    print(f"[maivn-connector] session {session_id} failed: {type(exc).__name__}")
