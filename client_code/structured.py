# pyright: basic
"""The card and tree a structured answer is shown in, matching mAIvn Studio.

Skulpt-safe (no annotations/typing). One row per field with a type icon beside
its key; nested objects and lists sit behind a native disclosure, so the tree
needs no script and no server round trip. Everything is escaped.
"""

import json

from .icons import svg_icon
from .markdown import escape_html

# Collections deeper than this start closed, the same depth Studio opens to.
_EXPANDED_DEPTH = 3

_ICONS = {
    "string": '<path d="M16 3a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2 1 1 0 0 1 1 1v1a2 2 0 0 1-2 2 1 1 0 0 '
    '0-1 1v2a1 1 0 0 0 1 1 6 6 0 0 0 6-6V5a2 2 0 0 0-2-2z"/><path d="M5 3a2 2 0 0 0-2 2v6a2 2 0 '
    "0 0 2 2 1 1 0 0 1 1 1v1a2 2 0 0 1-2 2 1 1 0 0 0-1 1v2a1 1 0 0 0 1 1 6 6 0 0 0 6-6V5a2 2 0 0 "
    '0-2-2z"/>',
    "number": '<line x1="4" x2="20" y1="9" y2="9"/><line x1="4" x2="20" y1="15" y2="15"/>'
    '<line x1="10" x2="8" y1="3" y2="21"/><line x1="16" x2="14" y1="3" y2="21"/>',
    "boolean": '<rect width="20" height="12" x="2" y="6" rx="6" ry="6"/>'
    '<circle cx="8" cy="12" r="2"/>',
    "object": '<path d="M8 3H7a2 2 0 0 0-2 2v5a2 2 0 0 1-2 2 2 2 0 0 1 2 2v5c0 1.1.9 2 2 2h1"/>'
    '<path d="M16 21h1a2 2 0 0 0 2-2v-5c0-1.1.9-2 2-2a2 2 0 0 1-2-2V5a2 2 0 0 0-2-2h-1"/>',
    "array": '<path d="M16 3h3a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1h-3"/>'
    '<path d="M8 21H5a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1h3"/>',
    "null": '<circle cx="12" cy="12" r="10"/><path d="M22 2 2 22"/>',
}
CHEVRON = svg_icon('<path d="m9 18 6-6-6-6"/>', 13)
COPY_ICON = svg_icon(
    '<rect width="14" height="14" x="8" y="8" rx="2" ry="2"/>'
    '<path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 0 2 .9 2 2"/>'
)


def value_type(value):
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if isinstance(value, str):
        return "string"
    if isinstance(value, (list, tuple)):
        return "array"
    if isinstance(value, dict):
        return "object"
    return "string"


def _icon(kind):
    return (
        '<span class="maivn-tree-icon" data-value-icon="'
        + kind
        + '" title="'
        + kind
        + ' value">'
        + svg_icon(_ICONS[kind], 12)
        + "</span>"
    )


def _primitive(value, kind):
    if kind == "null":
        return "null"
    if kind == "boolean":
        return "true" if value else "false"
    if kind == "string":
        return json.dumps(value if isinstance(value, str) else str(value), ensure_ascii=False)
    return str(value)


def _entries(value, kind):
    if kind == "array":
        return [("[" + str(index) + "]", item) for index, item in enumerate(value)]
    return [(str(key), item) for key, item in value.items()]


def shape(value):
    """ "Object · 2 fields" / "Array · 1 item": the one-line summary of a payload."""
    kind = value_type(value)
    if kind == "array":
        count = len(value)
        return "Array · " + str(count) + (" item" if count == 1 else " items")
    if kind == "object":
        count = len(value)
        return "Object · " + str(count) + (" field" if count == 1 else " fields")
    return kind.capitalize() + " · 1 value"


def _row(label, value, kind):
    return (
        '<div class="maivn-tree-row"><span class="maivn-tree-gutter" aria-hidden="true"></span>'
        + '<span class="maivn-tree-key">'
        + escape_html(label)
        + "</span>"
        + _icon(kind)
        + '<span class="maivn-tree-punctuation">:</span>'
        + '<span class="maivn-tree-value" data-value-type="'
        + kind
        + '">'
        + escape_html(_primitive(value, kind))
        + "</span></div>"
    )


def _children(value, kind, depth):
    rows = []
    for label, item in _entries(value, kind):
        item_kind = value_type(item)
        if item_kind in ("array", "object"):
            rows.append(_branch(label, item, item_kind, depth + 1))
        else:
            rows.append(_row(label, item, item_kind))
    if not rows:
        rows.append('<span class="maivn-tree-empty">Empty ' + kind + "</span>")
    return "".join(rows)


def _branch(label, value, kind, depth):
    opened = " open" if depth < _EXPANDED_DEPTH else ""
    return (
        '<details class="maivn-tree-branch"'
        + opened
        + '><summary class="maivn-tree-summary">'
        + '<span class="maivn-tree-chevron">'
        + CHEVRON
        + "</span>"
        + '<span class="maivn-tree-key">'
        + escape_html(label)
        + "</span>"
        + _icon(kind)
        + '<span class="maivn-tree-punctuation">:</span>'
        + '<span class="maivn-tree-collection">'
        + shape(value)
        + "</span>"
        + '<span class="maivn-tree-preview" aria-hidden="true">'
        + ("[…]" if kind == "array" else "{…}")
        + "</span></summary>"
        + '<div class="maivn-tree-guide" role="group">'
        + _children(value, kind, depth)
        + "</div></details>"
    )


def render_tree(value):
    kind = value_type(value)
    if kind in ("array", "object"):
        body = _children(value, kind, 0)
    else:
        body = (
            '<div class="maivn-tree-row"><span class="maivn-tree-value" data-value-type="'
            + kind
            + '">'
            + escape_html(_primitive(value, kind))
            + "</span></div>"
        )
    return '<div class="maivn-tree" role="group">' + body + "</div>"


def raw_json(value):
    try:
        return json.dumps(value, indent=2, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(value)


def render_structured(value, title):
    """The card: a title line with the payload's shape, then the tree and its raw form."""
    return (
        '<section class="maivn-structured" data-view="tree" aria-label="'
        + escape_html(title)
        + ' response">'
        + '<header class="maivn-structured-header"><h3>'
        + escape_html(title)
        + '</h3><span class="maivn-structured-shape">'
        + shape(value)
        + "</span></header>"
        + '<div class="maivn-structured-body">'
        + render_tree(value)
        + '<pre class="maivn-result maivn-structured-raw"><code>'
        + escape_html(raw_json(value))
        + "</code></pre></div></section>"
    )
