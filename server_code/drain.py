"""Event drain callable. Anvil-runtime-safe (no annotations)."""

import time

import anvil.server

from . import sessions, tables
from .sessions import NotAuthorizedError  # noqa: F401  (re-exported)

RPC_DRAIN = "maivn_drain_events"
_IDLE_SECONDS = 10


@anvil.server.callable(RPC_DRAIN)
def drain_events(*, session_id, session_secret, after_seq, limit=500):
    state = sessions.authorize(session_id, session_secret, allow_missing_agent=True)
    rows = tables.read_events(session_id, after_seq=after_seq, limit=limit)
    if not rows and _task_ended(state):
        failed = tables.finish_session(
            session_id,
            "failed",
            expected_task=state["task_id"],
            events=[
                (
                    "error",
                    {
                        "data": {
                            "message": "The background task ended before the answer arrived.",
                            "next": "Try again.",
                            "code": "task_ended",
                        }
                    },
                )
            ],
        )
        if failed:
            sessions.recover_usage(state)
        return tables.read_events(session_id, after_seq=after_seq, limit=limit)
    return rows


def _task_ended(state):
    if (
        state.get("status") != "running"
        or not state.get("task_id")
        or time.time() - state.get("last_activity", 0) < _IDLE_SECONDS
    ):
        return False
    try:
        task = anvil.server.get_background_task(state["task_id"])
        status = getattr(task, "get_termination_status", None)
        if callable(status):
            return status() in ("failed", "killed", "missing", "completed")
        running = getattr(task, "is_running", None)
        return callable(running) and running() is False
    except Exception:
        # Failure to query Anvil isn't proof a live task or approval has ended.
        return False


@anvil.server.callable("drain_events")
def drain_events_legacy(**kwargs):
    return drain_events(**kwargs)
