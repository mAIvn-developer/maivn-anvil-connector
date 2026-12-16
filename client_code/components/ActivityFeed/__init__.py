# pyright: basic, reportMissingModuleSource=false
"""Expandable timeline for the published mAIvn event stream."""

from ...markdown import escape_html
from ...styles import ensure_styles
from ._anvil_designer import ActivityFeedTemplate

_CHAT = ("assistant_chunk", "assistant_update", "final", "error")
_STATUS = {
    "running": "Running",
    "in_progress": "In progress",
    "pending": "To do",
    "completed": "Done",
    "failed": "Failed",
    "error": "Failed",
    "cancelled": "Cancelled",
}
_LABELS = {
    "tool_event": "Tool",
    "system_tool_start": "Tool started",
    "system_tool_complete": "Tool finished",
    "agent_assignment": "Agent assigned",
    "agent_activity": "Agent activity",
    "agent_final": "Agent finished",
    "agent_error": "Agent error",
    "task_list_updated": "Plan updated",
    "status_message": "Status",
    "artifact.available": "File ready",
    "interrupt_required": "Input requested",
    "interrupt_request": "Input requested",
}


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def _actor(source):
    actor = source.get("actor") or ""
    if isinstance(actor, dict):
        actor = actor.get("name") or actor.get("agent_name") or actor.get("id") or ""
    return actor


def _metrics(data, enrichment):
    metrics = []
    for section in ("memory", "redaction", "reevaluate"):
        for key, value in (enrichment.get(section) or {}).items():
            if _is_number(value):
                metrics.append(str(value) + " " + key.replace("_", " "))
    for key, unit in (("duration_ms", "ms"), ("elapsed_ms", "ms")):
        if _is_number(data.get(key)):
            metrics.append(str(int(data[key])) + " " + unit)
    if _is_number(data.get("progress")):
        progress = data["progress"]
        metrics.append(str(int(progress * 100 if progress <= 1 else progress)) + "%")
    return metrics


def render_evidence(snapshot, name):
    """A turn's public event trail and a summary by agent, without the underlying packets."""
    rows, total = snapshot
    groups = {}
    for row in rows:
        scope = row["scope"]
        counts = groups.setdefault(scope, {})
        label = row["label"]
        counts[label] = counts.get(label, 0) + 1
    summary = ""
    for scope, counts in groups.items():
        labels = [label + (" × " + str(n) if n > 1 else "") for label, n in counts.items()]
        summary += (
            "<li><strong>"
            + escape_html(scope)
            + "</strong><span>"
            + escape_html(" · ".join(labels))
            + "</span></li>"
        )
    return (
        '<section class="maivn-run-evidence" aria-label="Activity for this reply">'
        '<div class="maivn-evidence-switch" role="radiogroup" aria-label="Activity view">'
        '<label><input type="radio" name="' + name + '" value="trace" checked>Trace</label>'
        '<label><input type="radio" name="'
        + name
        + '" value="scope">Scope</label></div>'
        + ("<p>Showing the latest 100 events.</p>" if total > len(rows) else "")
        + '<ol class="maivn-feed-list" tabindex="0" aria-label="Recorded events">'
        + "".join(ActivityFeed._row_html(row) for row in rows)
        + '</ol><ul class="maivn-scope-list" aria-label="Activity by scope">'
        + summary
        + "</ul></section>"
    )


class ActivityFeed(ActivityFeedTemplate):
    def __init__(self, expanded=False, **properties):
        self._rows = []
        self._tools = {}
        self._tasks = []
        self._count = 0
        self._open = bool(expanded)
        self._ready = False
        self.init_components(expanded=expanded, **properties)
        ensure_styles(self)
        self._ready = True
        self._render()

    @property
    def has_content(self):
        """True once there is a plan or at least one event to show."""
        return self._count > 0 or bool(self._tasks)

    @property
    def expanded(self):
        return self._open

    @expanded.setter
    def expanded(self, value):
        self._open = bool(value)
        if self._ready:
            self._render()

    def reset(self):
        self._rows = []
        self._tools = {}
        self._tasks = []
        self._count = 0
        self._render()

    def snapshot(self):
        # The feed is reset for the next run. Retain only bounded, display-ready rows.
        return ([dict(row) for row in self._rows], self._count) if self._rows else None

    def add_event(self, event):
        if event.kind in _CHAT:
            return  # The transcript already owns these root conversation events.
        source_type = getattr(event, "source_type", "") or event.kind
        data = getattr(event, "data", None) or event.payload.get("data", {})
        data = data if isinstance(data, dict) else {}
        source = getattr(event, "source", None) or {}
        enrichment = getattr(event, "enrichment", None) or {}
        if event.kind == "task_list_updated" and isinstance(data.get("items"), list):
            self._tasks = [item for item in data["items"] if isinstance(item, dict)]
        label = (
            _LABELS.get(event.kind) or source_type.replace("_", " ").replace(".", " ").capitalize()
        )
        detail = event.text or enrichment.get("message") or self._summarize(data)
        actor = _actor(source)
        phase = enrichment.get("phase") or ""
        if phase:
            label = phase.replace("_", " ").capitalize()
        meta = " · ".join(str(value) for value in [actor] + _metrics(data, enrichment) if value)
        assignment = data.get("assignment")
        assignee = assignment.get("name") if isinstance(assignment, dict) else None
        scope = assignee or data.get("agent_name") or data.get("scope_name") or actor or "Run"
        row = {
            "label": label,
            "meta": meta,
            "detail": str(detail or ""),
            "status": "",
            "scope": str(scope),
        }
        if self._merge_tool(row, event, data, detail, meta):
            self._render()
            return
        self._rows.append(row)
        self._count += 1
        # Bound the rendered timeline; the session and panel event hook still receive every event.
        self._rows = self._rows[-100:]
        self._render()

    def _merge_tool(self, row, event, data, detail, meta):
        """Fold a tool event into its call's row; True if the call already had one.

        One row per tool call, moving from running to done, as Studio's tool cards do.
        A call seen for the first time turns ``row`` into its row and is remembered.
        """
        tool = data.get("tool") if isinstance(data.get("tool"), dict) else {}
        tool_id = data.get("tool_id") or tool.get("id")
        tool_name = data.get("tool_name") or tool.get("name")
        if not tool_id or not (
            tool_name or event.kind.startswith("system_tool") or event.kind == "tool_event"
        ):
            return False
        status = str(data.get("status") or tool.get("status") or "")
        if event.kind == "system_tool_complete" and status in ("", "running"):
            status = "completed"
        row.update(label="Tool", detail=str(tool_name or detail or "Tool"), status=status)
        existing = self._tools.get(str(tool_id))
        if existing is None:
            self._tools[str(tool_id)] = row
            return False
        existing.update(status=row["status"] or existing["status"])
        if meta:
            existing["meta"] = meta
        return True

    def toggle(self, **event_args):
        self.expanded = not self.expanded
        from anvil.js import get_dom_node

        header = get_dom_node(self).querySelector(".maivn-feed-header")
        if header is not None:
            header.focus({"preventScroll": True})

    @staticmethod
    def _summarize(data):
        if not isinstance(data, dict):
            return ""
        for key in ("message", "tool_name", "name", "title", "status", "phase"):
            value = data.get(key)
            if isinstance(value, (str, int, float)):
                return str(value)
        for key in ("tool", "scope", "assignment"):
            value = data.get(key)
            if isinstance(value, dict):
                return str(value.get("name") or value.get("label") or value.get("id") or "")
        return ""

    @staticmethod
    def _row_html(row):
        status = row.get("status") or ""
        chip = (
            '<span class="maivn-feed-status" data-status="'
            + escape_html(status)
            + '">'
            + escape_html(_STATUS.get(status, status.replace("_", " ")))
            + "</span>"
            if status
            else ""
        )
        return (
            '<li class="maivn-feed-item" data-status="'
            + escape_html(status)
            + '"><div class="maivn-feed-item-head">'
            '<span class="maivn-feed-kind">'
            + escape_html(row["label"])
            + "</span>"
            + chip
            + '<span class="maivn-feed-meta">'
            + escape_html(row["meta"])
            + "</span></div>"
            '<span class="maivn-feed-detail">' + escape_html(row["detail"]) + "</span></li>"
        )

    def _tasks_html(self):
        if not self._tasks:
            return ""
        done = sum(1 for item in self._tasks if item.get("status") == "completed")
        items = "".join(
            '<li data-status="'
            + escape_html(str(item.get("status") or "pending"))
            + '"><span class="maivn-task-mark" aria-hidden="true"></span><span>'
            + escape_html(str(item.get("title") or "Step"))
            + '</span><span class="maivn-input-label">'
            + escape_html(_STATUS.get(item.get("status"), str(item.get("status") or "")))
            + "</span></li>"
            for item in self._tasks
        )
        return (
            '<section class="maivn-tasks" aria-label="Plan"><div class="maivn-tasks-head">'
            "<span>Plan</span><span>"
            + str(done)
            + " of "
            + str(len(self._tasks))
            + " done</span></div><ol>"
            + items
            + "</ol></section>"
        )

    def _render(self):
        self.visible = self.has_content
        body = (
            '<ol class="maivn-feed-list">'
            + "".join(self._row_html(r) for r in self._rows)
            + "</ol>"
            if self._open
            else ""
        )
        if self._open and self._count > 100:
            body += '<p class="maivn-feed-limit">Showing the latest 100 events.</p>'
        expanded = "true" if self._open else "false"
        running = [r["detail"] for r in self._rows if r.get("status") == "running"]
        latest = self._rows[-1]["label"] if self._rows else ""
        now = ("Running " + running[-1]) if running else latest
        caret = '<svg width="12" height="12" viewBox="0 0 16 16" aria-hidden="true">'
        caret += (
            '<path d="M6 3l5 5-5 5" fill="none" stroke="currentColor" stroke-width="1.75" '
            'stroke-linecap="round" stroke-linejoin="round"/></svg>'
        )
        self.html = (
            '<div class="maivn-feed" data-open="'
            + expanded
            + '">'
            + self._tasks_html()
            + '<button type="button" class="maivn-feed-header" aria-expanded="'
            + expanded
            + '" onclick="anvil.call(this, \'toggle\')">'
            + caret
            + '<span class="maivn-feed-title">Activity</span>'
            + '<span class="maivn-feed-count">'
            + str(self._count)
            + "</span>"
            + ('<span class="maivn-feed-now">' + escape_html(now) + "</span>" if now else "")
            + "</button>"
            + body
            + "</div>"
        )
