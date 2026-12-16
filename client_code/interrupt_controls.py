# pyright: basic
"""Pure logic for choosing an interrupt input control. Skulpt-safe."""

_BOOLEAN = frozenset({"boolean", "bool", "yes_no", "confirm"})
_CHOICE = frozenset({"choice", "select", "enum"})


def control_kind(input_type, choices):
    """Return one of 'text' | 'boolean' | 'choice' for the given interrupt spec."""
    normalized = str(input_type or "").strip().lower()
    if normalized in _CHOICE or (choices and normalized not in _BOOLEAN):
        return "choice"
    if normalized in _BOOLEAN:
        return "boolean"
    return "text"


def default_options(kind, choices, approval=False):
    """The answers offered when a question names none: Yes/No, or one per choice.

    ``approval`` words a boolean as Approve/Deny. Values stay as given, so a caller that
    needs strings converts them.
    """
    if kind == "boolean":
        return [
            {"label": "Approve" if approval else "Yes", "value": "yes"},
            {"label": "Deny" if approval else "No", "value": "no"},
        ]
    return [{"label": str(c), "value": c} for c in (choices or [])]
