"""Describe an SDK interrupt for the browser: which control to show and what it needs.

Mirrors how mAIvn Studio classifies a question (``classifyCanonicalInterrupt``):
options and their descriptions, multi-select, an "Other" answer when the schema
does not close the list, typed form fields for an object answer, and the
header, explanation and provenance the agent supplied. Pure and side-effect free.
"""

_BOOLEAN = frozenset({"boolean", "bool", "yes_no", "confirm"})
_CHOICE = frozenset({"choice", "select", "enum"})
_SCALARS = frozenset({"string", "number", "integer", "boolean"})
_TEXT_LIMIT = 2048


def _text(value, limit=_TEXT_LIMIT):
    return str(value).strip()[:limit] if isinstance(value, str) and value.strip() else None


def _options(raw, values):
    options = []
    for item in raw if isinstance(raw, (list, tuple)) else ():
        if isinstance(item, dict) and _text(item.get("label")):
            value = item.get("value")
            options.append(
                {
                    "label": _text(item["label"], 80),
                    "description": _text(item.get("description"), 240),
                    "value": value if value is not None else item["label"],
                }
            )
    for value in values or ():
        if not any(
            type(value) is type(option["value"]) and value == option["value"] for option in options
        ):
            options.append({"label": str(value), "description": None, "value": value})
    return options


def _fields(schema):
    """Flat scalar properties become form fields; anything nested is answered as JSON."""
    properties = schema.get("properties")
    if not isinstance(properties, dict) or not properties:
        return None
    required = set(schema.get("required") or ())
    fields = []
    for name, prop in properties.items():
        prop = prop if isinstance(prop, dict) else {}
        kind = prop.get("type")
        if not isinstance(kind, str) or kind not in _SCALARS:
            return None
        field = {
            "name": str(name),
            "label": _text(prop.get("title"), 80) or str(name).replace("_", " ").capitalize(),
            "type": "choice" if prop.get("enum") else kind,
            "description": _text(prop.get("description"), 240),
            "required": name in required,
        }
        if prop.get("enum"):
            field["choices"] = list(prop["enum"])
            field["value_type"] = kind
        fields.append(field)
    return fields


def schema_for(input_type, choices=None, multi_select=False):
    """Response schema implied by a plain input type, optional choices and multi-select."""
    if multi_select:
        items = {"type": "string", "enum": list(choices)} if choices else {"type": "string"}
        return {"type": "array", "items": items}
    if input_type == "text" or input_type in _CHOICE:
        schema_type = "string"
    elif input_type in _BOOLEAN:
        schema_type = "boolean"
    else:
        schema_type = input_type
    return {"type": schema_type, "enum": list(choices)} if choices else {"type": schema_type}


def describe_interrupt(spec, schema=None):
    """Return the browser-safe description of one interrupt."""
    spec = spec if isinstance(spec, dict) else {}
    schema = schema if isinstance(schema, dict) else spec.get("response_schema") or {}
    schema = schema if isinstance(schema, dict) else {}
    input_type = str(schema.get("type") or spec.get("input_type") or "text").lower()
    items = schema.get("items")
    items = items if isinstance(items, dict) else {}
    closed = schema.get("enum") or items.get("enum")
    options = _options(spec.get("options"), closed or spec.get("choices"))
    multi = bool(spec.get("multi_select")) or input_type == "array"
    fields = _fields(schema) if input_type == "object" else None

    if input_type in _BOOLEAN:
        control = "boolean"
    elif options:
        control = "multi" if multi else "choice"
    elif input_type in _CHOICE:
        control = "choice"
    elif fields:
        control = "form"
    elif input_type in ("object", "array"):
        control = "json"
    elif input_type in ("number", "integer"):
        control = input_type
    else:
        control = "text"

    described = {
        "interrupt_id": spec.get("checkpoint_id") or spec.get("interrupt_id"),
        "prompt": _text(spec.get("question")) or _text(spec.get("prompt")) or "Input required",
        "control": control,
        # Earlier clients read these two; keep them meaningful.
        "input_type": "select" if control in ("choice", "multi") else input_type,
        "required": spec.get("required") is not False,
    }
    if options:
        described["options"] = options
        described["choices"] = [option["value"] for option in options]
        # An agent's suggestions leave room for another answer; a schema enum does not.
        described["allow_other"] = not closed and input_type not in _BOOLEAN
    if fields:
        described["fields"] = fields
    for key, limit in (("header", 64), ("explanation", 1024)):
        value = _text(spec.get(key), limit)
        if value:
            described[key] = value
    for key in ("kind", "prompt_source"):
        if isinstance(spec.get(key), str):
            described[key] = spec[key]
    if spec.get("is_private") is True:
        described["is_private"] = True
    for key in ("minimum", "maximum"):
        if isinstance(schema.get(key), (int, float)) and not isinstance(schema.get(key), bool):
            described[key] = schema[key]
    return described
