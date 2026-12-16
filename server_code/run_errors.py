"""Explain a failed run from its machine code, never from raw error text.

The platform's error codes are stable snake-case tokens (``maivn_contracts``'
API error envelope). Free-text details can carry provider output or private
values, so the browser only ever sees a fixed message and the next step to take.
"""

_DEFAULT = (
    "The agent run failed.",
    "Try again. If it keeps failing, check the server logs for this session.",
)

# (words found in the code, message, next step); the first match wins.
_RULES = (
    (
        ("sdk_missing",),
        "The mAIvn SDK isn't installed on this app's server.",
        "If you run this app: add maivn to the server's Python packages, then restart it.",
    ),
    (
        ("agent_unavailable",),
        "This agent isn't available right now.",
        "If you run this app: register the agent in a Server Module and set its API key "
        "(see the integration guide's setup section).",
    ),
    (
        ("authentication", "api_key", "unauthorized"),
        "The mAIvn API key was not accepted.",
        "Check the MAIVN_API_KEY App Secret and the key's status in the developer portal.",
    ),
    (
        ("authorization", "forbidden", "denied"),
        "This agent is not allowed to do that.",
        "Check the agent's permissions and the signed-in user's access, then try again.",
    ),
    (
        ("rate_limited", "too_many"),
        "Too many requests right now.",
        "Wait a moment, then try again.",
    ),
    (
        ("request_budget_exhausted",),
        "The request exceeded its spending limit.",
        "Ask the app owner to check the per-run budget and the model’s required reserve "
        "before retrying.",
    ),
    (
        ("budget", "quota", "limit", "plan", "credit", "insufficient"),
        "A usage limit was reached.",
        "Check your plan and budget in the developer portal, or try again later.",
    ),
    (
        ("timeout", "timed_out", "deadline", "idle"),
        "The run took too long and was stopped.",
        "Try again, or ask for something smaller.",
    ),
    (
        ("unavailable", "overloaded", "internal"),
        "mAIvn is temporarily unavailable.",
        "Try again in a minute.",
    ),
    (
        ("validation", "invalid", "bad_request", "too_large"),
        "The request was not valid.",
        "Check the message, attachments and tool arguments, then try again.",
    ),
    (
        ("vault_setup",),
        "The server couldn't open its private-data store, so the run didn't start.",
        "Try again. If it keeps failing, check the server's network connection, its API key "
        "and its local vault settings in the server logs.",
    ),
    (
        ("redaction", "vault", "private"),
        "Private data could not be handled safely, so the run stopped.",
        "Try again. Nothing private was sent to the model.",
    ),
    (
        ("cancel",),
        "The run was stopped.",
        "Send a new message to start again.",
    ),
)


def explain(code):
    """Return ``{"message", "next", "code"}`` for a machine error code (or None)."""
    token = code if isinstance(code, str) else ""
    token = token.strip().lower()[:64]
    message, next_step = _DEFAULT
    for words, rule_message, rule_next in _RULES:
        if token and any(word in token for word in words):
            message, next_step = rule_message, rule_next
            break
    explained = {"message": message, "next": next_step}
    if token and token.replace("_", "").isalnum():
        explained["code"] = token
    return explained
