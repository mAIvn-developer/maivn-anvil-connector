"""Demo-site usage limits. Anvil-runtime-safe (no annotations).

These protect the key of the published demo site only. Apps that depend on the
connector set their own: an ``authorize`` callback and, if they like, ``max_expense_usd``
per agent.
"""

import time
from datetime import datetime, timedelta, timezone

import anvil.server

from . import config, registry, tables

SHOWCASE_AGENTS = frozenset(
    ("basic_chat", "interrupt_approval", "swarm_research", "ask_maivn_docs")
)
# The demo site's daily budget, in tokens actually used. Each finished run reports its
# token counts, and they are added up for the day; once the day's total reaches this,
# no new demo run starts until midnight UTC. The SDK reports tokens, not dollars, so a
# dollar budget could only count each run at a worst-case guess. (On 2026-11-26 a docs
# answer settled at about $0.0014; the platform's hold for it was $0.3585.)
SHOWCASE_DAILY_TOKEN_BUDGET = 5_000_000

# Runs a day for each browser session on the demo site.
EXAMPLE_DAILY_CAP = 50
EXAMPLE_MAX_CHARS = 4000
_MAX_ACTIVE = 8
_LEASE_SECONDS = 1800

_counts = {}
_owner_provider = None


class UsageLimitError(anvil.server.AnvilWrappedError):
    """Raised when a showcase example exceeds its usage cap."""


def set_owner_provider(provider):
    global _owner_provider
    _owner_provider = provider


def _owner():
    if _owner_provider is not None:
        return _owner_provider()
    return "anonymous"


def enforce_start(*, example, messages):
    if example is None:
        return
    if messages and len(str(messages[-1].get("content", ""))) > EXAMPLE_MAX_CHARS:
        raise UsageLimitError("Message too long for the demo. Try a shorter prompt.")
    key = f"{_owner()}::{example}"
    used = _counts.get(key, 0)
    if used >= EXAMPLE_DAILY_CAP:
        raise UsageLimitError("That's today's demo limit. Connect your own API key to keep going.")
    _counts[key] = used + 1


def run_ceiling(agent_key):
    """The spend ceiling the app registered for this agent, or None."""
    return registry.run_ceiling(agent_key)


def run_tokens(usage):
    """Tokens a finished run used, from its reported counts (0 when it reported none)."""
    if not isinstance(usage, dict):
        return 0

    def count(name):
        value = usage.get(name)
        return value if isinstance(value, int) and not isinstance(value, bool) else 0

    total = count("total_tokens")
    if total > 0:
        return total
    # Cached input is still input the model read, so it counts against the budget.
    return sum(
        count(name)
        for name in (
            "input_tokens",
            "output_tokens",
            "cache_read_tokens",
            "cache_creation_tokens",
            "cache_read_input_tokens",
            "cache_creation_input_tokens",
        )
    )


def record_showcase_tokens(agent_key, usage, fetch=None, *, run_id=None):
    """Add a finished demo run's tokens to today's total. Customer apps are not counted.

    ``fetch`` returns the platform's own counts for the run; it is asked only when the
    run's final event reported none.
    """
    if not config.is_showcase() or agent_key not in SHOWCASE_AGENTS:
        return
    tokens = run_tokens(usage)
    if tokens == 0 and fetch is not None:
        tokens = run_tokens(fetch())
    if run_id:
        if _settle(run_id, tokens):
            return _next_deferred()
        return None
    if tokens > 0:
        _add_showcase_tokens(tokens)


def showcase_history(messages):
    """Bound context without changing the transcript or splitting a prior turn."""
    from .docs_assistant import split_reading

    if any(
        m.get("role", "user") not in ("user", "assistant")
        or not isinstance(m.get("content"), str)
        or m.get("attachments")
        for m in messages
    ):
        raise UsageLimitError("Ask mAIvn accepts text questions only.")
    if not messages or messages[-1].get("role", "user") != "user":
        raise UsageLimitError("Enter a question to start.")
    _, question = split_reading(messages[-1]["content"])
    if not question.strip() or len(question) > EXAMPLE_MAX_CHARS:
        raise UsageLimitError("Enter a question between 1 and 4,000 characters.")
    start = len(messages) - 1
    size = len(messages[start]["content"])
    for index in range(start - 1, max(-1, len(messages) - 21), -1):
        size += len(messages[index]["content"])
        if size > 16000:
            break
        if messages[index].get("role") == "user":
            start = index
    return [{"role": m.get("role", "user"), "content": m["content"]} for m in messages[start:]]


def enforce_showcase_start(agent_key, messages, *, run_id=None):
    """Bound demo-site use by registered agent key, never a browser-supplied flag.

    Only the demo site itself is limited here: a customer app that registers an agent
    under the same key (the guide's example uses "ask_maivn_docs") is not. Browser
    sessions are not identities, so the shared daily cap also limits fresh sessions.
    """
    if not config.is_showcase() or agent_key not in SHOWCASE_AGENTS:
        return messages
    if agent_key == "ask_maivn_docs":
        messages = showcase_history(messages)
    elif len(messages) > 20 or sum(len(str(m.get("content", ""))) for m in messages) > 16000:
        raise UsageLimitError("This conversation is too long. Start a new chat.")
    owner = anvil.server.get_session_id()
    if not owner:
        raise UsageLimitError("Open this site in a browser to start a chat.")
    _claim_showcase_budget(owner, run_id=run_id)
    return messages


def _today(run_id=None):
    """Charge the UTC admission day even if the run crosses midnight."""
    day = run_id.split(":", 1)[0] if run_id else datetime.now(timezone.utc).date().isoformat()
    budget_id = "_showcase_usage:" + day
    row = tables.app_tables.maivn_events.get(session_id=budget_id)
    state = dict(row["payload"]) if row is not None else {}
    state.setdefault("total", 0)
    state.setdefault("tokens", 0)
    state.setdefault("visitors", {})
    return budget_id, row, state


def _save(budget_id, row, state):
    if row is None:
        tables.append_event(budget_id, seq=0, kind="_showcase_budget", payload=state)
    else:
        row["payload"] = state


@tables._transaction
def _add_showcase_tokens(tokens):
    budget_id, row, state = _today()
    state["tokens"] = state["tokens"] + tokens
    _save(budget_id, row, state)
    print(
        f"[maivn-connector] demo usage today: {state['tokens']:,} of "
        f"{SHOWCASE_DAILY_TOKEN_BUDGET:,} tokens (this run {tokens:,})"
    )


@tables._transaction
def _settle(run_id, tokens):
    """The worker and cancellation recovery may both observe the same completion."""
    budget_id, row, state = _today(run_id)
    active = dict(state.get("active", {}))
    deferred = dict(state.get("deferred", {}))
    if run_id not in active and run_id not in deferred:
        return False
    active.pop(run_id, None)
    deferred.pop(run_id, None)
    state.get("last_checked", {}).pop(run_id, None)
    state.update(active=active, tokens=state["tokens"] + tokens, deferred=deferred)
    _save(budget_id, row, state)
    print(
        f"[maivn-connector] demo usage today: {state['tokens']:,} of "
        f"{SHOWCASE_DAILY_TOKEN_BUDGET:,} tokens (this run {tokens:,})"
    )
    return True


def _next_deferred():
    """One retry per completion, oldest check first across the two retained UTC days."""
    today = datetime.now(timezone.utc).date()
    candidates = []
    for day in (today, today - timedelta(days=1)):
        _, _, state = _today(day.isoformat())
        checked = state.get("last_checked", {})
        for run_id, sdk_id in state.get("deferred", {}).items():
            candidates.append((checked.get(run_id, 0), run_id, sdk_id))
    if candidates:
        _, run_id, sdk_id = min(candidates)
        return run_id, sdk_id
    return None


def defer_usage(run_id, sdk_session_id, *, ended=False):
    if not run_id or not sdk_session_id or not config.is_showcase():
        return
    try:
        _remember_usage(run_id, sdk_session_id, ended)
    except Exception:
        print("[maivn-connector] could not queue demo usage")


@tables._transaction
def _remember_usage(run_id, sdk_session_id, ended):
    budget_id, row, state = _today(run_id)
    deferred = dict(state.get("deferred", {}))
    active = dict(state.get("active", {}))
    if run_id not in active and run_id not in deferred:
        return
    if ended:
        # A missing receipt does not mean a confirmed stop is still executing.
        # Keep its accounting identity until settlement, without occupying a slot.
        active.pop(run_id, None)
        state["active"] = active
    deferred[run_id] = sdk_session_id
    state["deferred"] = deferred
    state.setdefault("last_checked", {})[run_id] = time.time()
    _save(budget_id, row, state)


@tables._transaction
def _claim_showcase_budget(owner, *, run_id=None):
    budget_id, row, state = _today(run_id)
    visitors = dict(state["visitors"])
    used = visitors.get(owner, 0)
    if used >= EXAMPLE_DAILY_CAP:
        raise UsageLimitError(
            "You've used today's free runs on this site. Create a developer account at "
            "developer.maivn.io to keep going with your own key."
        )
    if state["tokens"] >= SHOWCASE_DAILY_TOKEN_BUDGET:
        raise UsageLimitError("That's today's limit for this site. It resets at midnight UTC.")
    if run_id:
        now = time.time()
        active = dict(state.get("active", {}))
        if sum(expiry > now for expiry in active.values()) >= _MAX_ACTIVE:
            raise UsageLimitError("All demo conversations are busy. Please try again shortly.")
        active[run_id] = now + _LEASE_SECONDS
        state["active"] = active
    visitors[owner] = used + 1
    state.update(total=state["total"] + 1, visitors=visitors)
    _save(budget_id, row, state)


def reset():
    _counts.clear()
