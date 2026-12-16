"""Agent registry. Anvil-runtime-safe (no annotations)."""

from decimal import Decimal, InvalidOperation

import anvil.server

_agents = {}
_callbacks = {}
_ceilings = {}


class UnknownAgentError(KeyError):
    """Raised when a session references an unregistered agent key."""


class RunUnavailableError(anvil.server.AnvilWrappedError, UnknownAgentError):
    """An explained refusal the browser may show as is: the agent is not available here."""


def register_agent(
    key,
    agent,
    *,
    cancel=None,
    authorize=None,
    interrupt_client=None,
    interrupt_mode="remote",
    max_expense_usd=None,
):
    """Expose a maivn Agent/Swarm under a string key the client can request.

    ``max_expense_usd`` (a decimal string such as ``"0.50"``) caps what each run of
    this agent may spend; the platform stops a run that reaches it. Before each model
    call the platform holds that call's worst case, so the cap must cover the hold.
    """
    if cancel is not None and not callable(cancel):
        raise TypeError("cancel must be callable")
    if authorize is not None and not callable(authorize):
        raise TypeError("authorize must be callable")
    if interrupt_mode not in ("local", "remote"):
        raise ValueError("interrupt_mode must be local or remote")
    if interrupt_client is not None and not callable(
        getattr(interrupt_client, "submit_interrupt_response", None)
    ):
        raise TypeError("interrupt_client must support submit_interrupt_response")
    ceiling = _expense_ceiling(max_expense_usd)
    _agents[key] = agent
    _callbacks[key] = (cancel, authorize, interrupt_client, interrupt_mode)
    _ceilings[key] = ceiling


def _expense_ceiling(value):
    if value is None:
        return None
    try:
        amount = Decimal(str(value))
    except InvalidOperation:
        raise ValueError("max_expense_usd must be a decimal amount such as '0.25'") from None
    if not amount.is_finite() or amount <= 0:
        raise ValueError("max_expense_usd must be more than zero")
    return str(value)


def run_ceiling(key):
    """The spend ceiling this agent was registered with, or None."""
    return _ceilings.get(key)


def resolve_agent(key):
    try:
        return _agents[key]
    except KeyError as exc:
        raise UnknownAgentError(
            f"No agent registered for key {key!r}. Call register_agent({key!r}, agent) at import."
        ) from exc


def authorize_agent(key):
    resolve_agent(key)
    authorize = _callbacks[key][1]
    if authorize is not None and authorize() is not True:
        raise PermissionError("Agent unavailable")


def cancel_agent(key, sdk_session_id):
    cancel = _callbacks.get(key, (None, None, None, "remote"))[0]
    if cancel is not None and sdk_session_id:
        # The SDK returns None on success. Custom callbacks may explicitly decline.
        return cancel(sdk_session_id) is not False
    return False


def cancel_status(key, sdk_session_id):
    """Return (stop confirmed, already finished) for either side of the startup race."""
    try:
        return cancel_agent(key, sdk_session_id), False
    except Exception as exc:
        # The platform may have finished before the worker saved its final.
        if (
            getattr(exc, "status_code", None) == 409
            and getattr(exc, "code", None) == "invoke_not_running"
        ):
            return False, True
        print("[maivn-connector] remote cancellation not confirmed")
        return False, False


def interrupt_client(key):
    resolve_agent(key)
    return _callbacks[key][2]


def interrupt_mode(key):
    resolve_agent(key)
    return _callbacks[key][3]


def reset():
    _agents.clear()
    _callbacks.clear()
    _ceilings.clear()
