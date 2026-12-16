"""Session lifecycle callables. Anvil-runtime-safe (no annotations)."""

import secrets
from datetime import datetime, timezone

import anvil.server

from . import config, limits, registry, tables
from .run_errors import explain

# Namespaced to avoid colliding with host-app @anvil.server.callable names.
RPC_START = "maivn_start_session"
RPC_CANCEL = "maivn_cancel_session"


class NotAuthorizedError(anvil.server.AnvilWrappedError):
    """Raised when a caller uses a session it does not own."""


def is_authorized(session_id, session_secret):
    return _matches(tables.read_session(session_id), session_secret)


def _matches(state, session_secret):
    bound = state.get("owner_id")
    return (
        isinstance(session_secret, str)
        and bool(session_secret)
        and isinstance(bound, str)
        and secrets.compare_digest(bound.encode("utf-8"), session_secret.encode("utf-8"))
    )


def owner_of(session_id):
    return tables.read_session_owner(session_id)


def bind_owner(session_id, session_secret, agent_key=None):
    """Bind a session id to a client-held secret (tests and advanced wiring).

    ``start_session`` generates the secret and stores it as a sentinel row in
    ``maivn_events`` (seq 0, kind ``_session_owner``) so ``drain_events`` can
    authorize callers on any server instance without relying on Anvil session ids.
    """
    tables.bind_session_owner(session_id, session_secret, agent_key=agent_key)


def agent_key_of(session_id):
    return tables.read_session_agent_key(session_id)


@anvil.server.callable(RPC_START)
def start_session(*, agent_key, messages, example=None, session_id=None, session_secret=None):
    if not isinstance(agent_key, str) or not agent_key or not isinstance(messages, list):
        raise ValueError("Invalid agent or messages")
    if not all(isinstance(message, dict) for message in messages):
        raise ValueError("Invalid messages")
    if session_id is not None:
        state = tables.read_session(session_id)
        if not _matches(state, session_secret):
            raise NotAuthorizedError("Not authorized for this session.")
        if state.get("agent_key") != agent_key:
            raise ValueError("Session agent does not match")
    elif session_secret is not None:
        raise ValueError("A session ID is required")
    try:
        registry.authorize_agent(agent_key)
    except registry.UnknownAgentError:
        # No rows for a key nobody registered; the browser shows the explanation.
        explained = explain("agent_unavailable")
        raise registry.RunUnavailableError(explained["message"] + " " + explained["next"]) from None
    run_id = datetime.now(timezone.utc).date().isoformat() + ":" + secrets.token_urlsafe(16)
    showcase = config.is_showcase() and agent_key in limits.SHOWCASE_AGENTS
    if not showcase:
        limits.enforce_start(example=example, messages=messages)
    messages = limits.enforce_showcase_start(agent_key, messages, run_id=run_id)
    claimed = False
    try:
        if session_id is None:
            session_id = secrets.token_urlsafe(24)
            session_secret = secrets.token_urlsafe(24)
            tables.claim_session(
                session_id, run_id=run_id, new_owner=session_secret, agent_key=agent_key
            )
        else:
            tables.claim_session(session_id, run_id=run_id)
        claimed = True
        task = anvil.server.launch_background_task(
            "run_agent_session",
            session_id=session_id,
            agent_key=agent_key,
            messages=messages,
            run_id=run_id,
        )
    except Exception:
        if claimed:
            tables.finish_session(session_id, "failed", run_id=run_id)
        if showcase:
            limits._settle(run_id, 0)
        raise
    task_id = task.get_id() if hasattr(task, "get_id") else task.id
    if tables.set_task_id(session_id, task_id, run_id=run_id):
        _kill(task_id)
    return {"session_id": session_id, "session_secret": session_secret}


@anvil.server.callable("start_session")
def start_session_legacy(**kwargs):
    return start_session(**kwargs)


@anvil.server.callable(RPC_CANCEL)
def cancel_session(*, session_id, session_secret, after_seq=None):
    authorize(session_id, session_secret)
    state = tables.cancel_session(session_id)
    if state is None:
        if after_seq is None:
            return {"remote_cancelled": False, "finished": True}
        return {
            "remote_cancelled": False,
            "finished": True,
            "rows": tables.read_events(session_id, after_seq=after_seq),
        }
    sdk_id = state.get("sdk_session_id")
    # If invoke is already in flight, the first SDK event is our only way to
    # identify it. Its worker will see the cancelled owner and stop that exact run.
    if not sdk_id and state.get("worker_started"):
        return {"remote_cancelled": False}
    # Cancellation won the transaction before the worker claimed this run.
    # The worker cannot contact the provider, even if killing the task fails.
    remote = bool(not sdk_id and state.get("run_id") and state.get("worker_started") is False)
    finished = False
    if sdk_id:
        remote, finished = registry.cancel_status(state.get("agent_key"), sdk_id)
    _kill(state.get("task_id"))
    recover_usage(state, ended=remote or finished)
    if finished:
        return {"remote_cancelled": False, "finished": True}
    return {"remote_cancelled": remote}


def _kill(task_id):
    if task_id:
        try:
            anvil.server.get_background_task(task_id).kill()
        except Exception:
            print("[maivn-connector] local task stop not confirmed")


def recover_usage(state, *, ended=False):
    """A killed worker may never reach its own usage settlement."""
    key, run_id = state.get("agent_key"), state.get("run_id")
    if not run_id or not config.is_showcase() or key not in limits.SHOWCASE_AGENTS:
        return
    sdk_id = state.get("sdk_session_id")
    if not sdk_id:
        limits._settle(run_id, 0)
        return
    try:
        anvil.server.launch_background_task(
            "maivn_settle_usage", run_id=run_id, agent_key=key, sdk_session_id=sdk_id, ended=ended
        )
    except Exception:
        limits.defer_usage(run_id, sdk_id, ended=ended)
        print("[maivn-connector] could not schedule usage recovery")


@anvil.server.callable("cancel_session")
def cancel_session_legacy(**kwargs):
    return cancel_session(**kwargs)


def authorize(session_id, session_secret, allow_missing_agent=False):
    """Check the session secret, then that the session's agent is still available."""
    state = tables.read_session(session_id)
    if not _matches(state, session_secret):
        raise NotAuthorizedError("Not authorized for this session.")
    agent_key = state.get("agent_key")
    if agent_key is not None or not allow_missing_agent:
        registry.authorize_agent(agent_key)
    return state


def reset():
    tables.reset_session_owners()
