# pyright: basic, reportMissingModuleSource=false
"""Scrolling transcript in mAIvn Studio's message format.

Skulpt-safe (no annotations/typing). The assistant's reply is the page itself
and carries no visible name; the person's own turn is the one set into a
surface, on the opposite side. A typed answer is shown as a card with a tree,
files the agent returned can be downloaded, and each reply can show how long
the run took and what it used. Every colour, border and font resolves through
the ``--maivn-*`` variables in ``styles.py``.

Messages are kept as data and drawn from it, so a reply can gain its files or
run details after it arrives. Buttons raise ``action`` (``x-action``) events:
``retry``, ``reuse`` (with ``text``) and ``download`` (with ``file``).
"""

from anvil.js import get_dom_node

from ...icons import svg_icon
from ...markdown import escape_html, render_markdown
from ...structured import COPY_ICON, render_structured
from ...styles import ensure_styles
from ...ui import file_size
from ._anvil_designer import MessageListTemplate

_CONTAINER = (
    '<div class="maivn-transcript" role="region" aria-label="Conversation" tabindex="0">'
    '<div class="maivn-transcript-inner">{rows}</div></div>'
)


def _copy_button(selector, label):
    # Only copy this message's displayed text or its own escaped source.
    return (
        '<button type="button" class="maivn-message-copy" aria-label="'
        + label
        + '" title="'
        + label
        + '" '
        "onclick=\"const s=this.closest('.maivn-msg').querySelector('"
        + selector
        + "');const note=this.nextElementSibling;"
        "const done=ok=&gt;{clearTimeout(this.copyTimer);"
        "this.classList.toggle('maivn-copied',ok);"
        "note.textContent=ok?'Copied':'Copy failed. Select the text to copy it.';"
        "this.copyTimer=setTimeout(()=&gt;{note.textContent='';"
        "this.classList.remove('maivn-copied')},ok?2000:5000)};"
        "if(navigator.clipboard){navigator.clipboard.writeText(s.textContent)"
        '.then(()=&gt;done(true),()=&gt;done(false))}else{done(false)}">'
        + COPY_ICON
        + '</button><span class="maivn-copy-note" role="status"></span>'
    )


_COPY_USER = _copy_button(".maivn-user-text", "Copy your message")
_COPY = _copy_button(".maivn-message-source", "Copy message")
_COPY_DATA = _copy_button(".maivn-structured-raw", "Copy structured output")


def _view_button(index, view, raw):
    label = ("Tree" if raw else "Raw JSON") if view == "structured" else ("Rich" if raw else "Raw")
    return (
        '<button type="button" class="maivn-'
        + view
        + '-toggle" aria-pressed="'
        + ("true" if raw else "false")
        + "\" onclick=\"anvil.call(this, 'toggle_view', "
        + str(index)
        + ", '"
        + view
        + "')\">"
        + label
        + "</button>"
    )


_RETRY_ICON = svg_icon('<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/>')
_REUSE_ICON = svg_icon('<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/>')
_FILE_ICON = svg_icon(
    '<path d="M15 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V7Z"/><path d="M14 2v5h6"/>'
)
_DOWNLOAD_ICON = svg_icon(
    '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/>'
    '<path d="M12 15V3"/>'
)
_LOCK_ICON = svg_icon(
    '<rect width="18" height="11" x="3" y="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>'
)

_PROCESSING = (
    '<div class="maivn-msg maivn-msg-assistant maivn-msg-processing">'
    '<div class="maivn-msg-body">'
    '<div class="maivn-processing" role="status" aria-label="Working">'
    '<span class="maivn-processing-label">{label}</span>'
    '<span class="maivn-processing-dots" aria-hidden="true">'
    "<i></i><i></i><i></i>"
    "</span>"
    '<span class="maivn-processing-time">{elapsed}</span>'
    "</div>"
    "</div>"
    "</div>"
)

_ACTORS = {"user": "You", "assistant": "Assistant", "error": "Assistant"}
_STATES = {"streaming": "Streaming", "failed": "Failed"}


def duration(ms):
    if not isinstance(ms, (int, float)):
        return ""
    seconds = ms / 1000.0
    if seconds < 60:
        return str(round(seconds, 1)) + " s"
    return str(int(seconds // 60)) + " min " + str(int(seconds % 60)) + " s"


def _count(value):
    text = str(int(value))
    groups = []
    while len(text) > 3:
        groups.insert(0, text[-3:])
        text = text[:-3]
    return ",".join([text] + groups)


class MessageList(MessageListTemplate):
    def __init__(
        self, empty_title="", empty_message="Your conversation will appear here.", **properties
    ):
        self._empty_title = empty_title
        self._empty_message = empty_message
        self._rows = []
        self._streaming_index = None
        self._processing = False
        self._processing_label = "Working"
        self._elapsed = ""
        self._previews = []
        self._ready = False
        self.init_components(empty_title=empty_title, empty_message=empty_message, **properties)
        ensure_styles(self)
        self._ready = True
        self._render()

    @property
    def empty_title(self):
        return self._empty_title

    @empty_title.setter
    def empty_title(self, value):
        self._empty_title = value or ""
        if self._ready:
            self._render()

    @property
    def empty_message(self):
        return self._empty_message

    @empty_message.setter
    def empty_message(self, value):
        self._empty_message = value or ""
        if self._ready:
            self._render()

    # MARK: public API

    def add_user(self, text, attachments=None):
        files = []
        for media in attachments or []:
            files.append(
                {
                    "name": str(getattr(media, "name", None) or "Attachment"),
                    "size": getattr(media, "length", None),
                    "type": str(getattr(media, "content_type", None) or ""),
                    "url": self._preview_url(media),
                }
            )
        self._settle_streaming()
        self._rows.append({"role": "user", "text": text, "attachments": files})
        self._render()

    def clear(self):
        """Remove every message and show the empty state again."""
        self._rows = []
        self._streaming_index = None
        self._processing = False
        for preview in self._previews:
            try:
                preview.revoke()
            except Exception:
                pass
        self._previews = []
        self._render()

    def show_processing(self, label="Working"):
        self._processing = True
        self._processing_label = label or "Working"
        self._elapsed = ""
        self._settle_streaming()
        self._render()

    def hide_processing(self):
        if self._processing:
            self._processing = False
            self._render()

    def set_elapsed(self, seconds):
        """Show how long the run has been working, without redrawing the transcript."""
        self._elapsed = str(int(seconds)) + " s" if seconds is not None else ""
        node = get_dom_node(self).querySelector(".maivn-processing-time")
        if node is not None:
            node.textContent = self._elapsed

    def update_streaming(self, text):
        row = {
            "role": "assistant",
            "html": render_markdown(text, links=False),
            "state": "streaming",
        }
        if self._streaming_index is not None and not self._processing:
            # Fast path: redraw only the reply that is streaming, not the conversation.
            self._rows[self._streaming_index] = row
            node = get_dom_node(self).querySelector(".maivn-transcript")
            selector = '[data-message-index="' + str(self._streaming_index) + '"] .maivn-msg-body'
            body = node.querySelector(selector) if node else None
            if body is not None:
                follow = node.scrollHeight - node.scrollTop - node.clientHeight < 64
                body.innerHTML = row["html"]
                if follow:
                    node.scrollTop = node.scrollHeight
                return
        self._processing = False
        if self._streaming_index is None:
            self._streaming_index = len(self._rows)
            self._rows.append(row)
        else:
            self._rows[self._streaming_index] = row
        self._render()

    def finalize_assistant(self, text, result=None, details=None, files=None, activity=None):
        """Show the finished reply, with its typed result, run details and returned files.

        ``details`` may hold ``duration_ms``, ``token_usage`` and ``private_values``;
        ``files`` is a list of ``{"filename", "mime_type", "size_bytes"}`` dicts.
        """
        self._processing = False
        if isinstance(result, str) and text.strip() in (result, '"' + result + '"'):
            text, result = result, None
        body = render_markdown(text)
        if text.strip():
            body = '<div class="maivn-written">' + body + "</div>"
        if result is not None:
            # Studio's naming: data beside a written reply is a result; a typed
            # answer that arrives on its own is the output.
            title = "Structured Result" if text.strip() else "Structured Output"
            body += render_structured(result, title)
        row = {
            "role": "assistant",
            "html": body,
            "source": text,
            "structured": result is not None,
            "details": dict(details or {}),
            "files": list(files or []),
        }
        # Render the snapshot once. Later turns need not rebuild every preceding trace.
        index = self._streaming_index if self._streaming_index is not None else len(self._rows)
        row["details_html"] = self._details_html(row["details"], activity, index)
        if self._streaming_index is not None:
            self._rows[self._streaming_index] = row
        else:
            self._rows.append(row)
        self._streaming_index = None
        self._render()

    def set_reply_activity(self, activity):
        """Change the latest completed reply when its host toggles activity visibility."""
        index = self._latest_reply()
        if index is not None and "source" in self._rows[index]:
            row = self._rows[index]
            row["details_html"] = self._details_html(row["details"], activity, index)
            self._render()

    def set_files(self, files):
        """Attach (or update) the files of the latest reply."""
        for row in reversed(self._rows):
            if row["role"] == "assistant" and row.get("state") != "streaming":
                row["files"] = list(files or [])
                self._render()
                return

    def _settle_streaming(self):
        """The reply that was streaming has stopped: keep its text, drop the Streaming label."""
        if self._streaming_index is not None:
            self._rows[self._streaming_index].pop("state", None)
        self._streaming_index = None

    def add_error(self, text, next_step=None, retry=False):
        self._processing = False
        self._settle_streaming()
        self._rows.append({"role": "error", "text": text, "next": next_step, "retry": bool(retry)})
        self._render()

    def add_notice(self, text, retry=False):
        self._processing = False
        self._settle_streaming()
        self._rows.append({"role": "notice", "text": text, "retry": bool(retry)})
        self._render()

    def pause_streaming(self):
        """Settle the preview while the run waits for input."""
        self._processing = False
        if self._streaming_index is not None:
            self._rows[self._streaming_index].pop("state", None)
        self._render()

    def add_interrupt_answer(self, prompt, answer):
        """Keep an immutable, escaped record of the response that resumed a run."""
        if self._streaming_index is not None:
            # The full reply appears after the response that resumed it.
            self._rows.pop(self._streaming_index)
            self._streaming_index = None
        self._rows.append({"role": "record", "prompt": str(prompt), "answer": str(answer)})
        self._render()

    def remove_last_reply(self):
        """Drop everything after the latest message of yours, so a run can be retried."""
        for index in range(len(self._rows) - 1, -1, -1):
            if self._rows[index]["role"] == "user":
                self._rows = self._rows[: index + 1]
                self._streaming_index = None
                self._render()
                return True
        return False

    def message_action(self, name="", index=0, **event_args):
        """Called from the message buttons; raises ``x-action`` and ``action``."""
        index = int(index)
        if not 0 <= index < len(self._rows) or name not in ("retry", "reuse", "download"):
            return
        row = self._rows[index]
        args = {"action": name}
        if name == "reuse":
            args["text"] = row.get("text") or ""
        if name == "download":
            files = row.get("files") or []
            position = int(event_args.get("position") or 0)
            if not 0 <= position < len(files):
                return
            args["file"] = files[position]
        self.raise_event("x-action", **args)
        self.raise_event("action", **args)

    def download_file(self, index=0, position=0, **event_args):
        self.message_action("download", index, position=position)

    # MARK: internals

    def _preview_url(self, media):
        content_type = str(getattr(media, "content_type", None) or "")
        if not content_type.startswith("image/"):
            return None
        try:
            from anvil.media import TempUrl

            preview = TempUrl(media)
            self._previews.append(preview)
            return preview.url
        except Exception:
            return None  # Not available here; the file card still names it.

    def _latest_reply(self):
        for index in range(len(self._rows) - 1, -1, -1):
            if self._rows[index]["role"] in ("assistant", "error", "notice"):
                return index
        return None

    def _row_html(self, index, row):
        role = row["role"]
        if role == "record":
            return (
                '<div class="maivn-answer-record"><span>Response sent</span><strong>'
                + escape_html(row["answer"])
                + "</strong><span>"
                + escape_html(row["prompt"])
                + "</span></div>"
            )
        if role == "notice":
            retry = ""
            if row.get("retry") and index == self._latest_reply():
                retry = self._action_button(
                    "retry", index, _RETRY_ICON + "Try again", "maivn-error-retry"
                )
            return (
                '<div class="maivn-msg maivn-msg-assistant"><div class="maivn-msg-body">'
                '<p role="status">' + escape_html(row["text"]) + "</p>" + retry + "</div></div>"
            )
        state = row.get("state") or ("failed" if role == "error" else "")
        cls = "maivn-msg maivn-msg-" + role + (" maivn-msg-" + state if state else "")
        actor = _ACTORS.get(role, "")
        status = _STATES.get(state, "")
        header = '<span class="maivn-msg-role">' + actor + "</span>" if role == "user" else ""
        if status:
            header += (
                '<span class="maivn-msg-status" data-tone="' + state + '">' + status + "</span>"
            )
        private = (row.get("details") or {}).get("private_values")
        if private:
            noun = "value" if private == 1 else "values"
            header += (
                '<span class="maivn-msg-private" title="mAIvn kept these out of the model\'s view '
                'and restored them only in this reply.">'
                + _LOCK_ICON
                + str(private)
                + " private "
                + noun
                + " protected</span>"
            )
        label = actor + " message" + (", " + status if status else "")
        body = ""
        if role == "user":
            body = '<div class="maivn-user-text">' + escape_html(row.get("text") or "") + "</div>"
            body += self._attachments_html(row.get("attachments") or [])
        elif role == "error":
            body = '<p class="maivn-error-text">' + escape_html(row.get("text") or "") + "</p>"
            if row.get("next"):
                body += '<p class="maivn-error-next">' + escape_html(row["next"]) + "</p>"
            if row.get("retry") and index == self._latest_reply():
                body += self._action_button(
                    "retry", index, _RETRY_ICON + "Try again", "maivn-error-retry"
                )
        else:
            body = row.get("html") or ""
            if row.get("rich_raw"):
                body = body.replace('class="maivn-written"', 'class="maivn-written" hidden', 1)
            if row.get("structured_raw"):
                body = body.replace('data-view="tree"', 'data-view="raw"', 1)
            if (row.get("source") or "").strip():
                source = '<span class="maivn-message-source"'
                source += ">" if row.get("rich_raw") else " hidden>"
                source += escape_html(row["source"]) + "</span>"
                # Keep raw Markdown next to the rich reply and ahead of any JSON output.
                body = source + body
            body += self._files_html(index, row.get("files") or [])
            body += row.get("details_html") or ""
        actions = self._actions_html(index, row)
        return (
            '<article class="'
            + cls
            + '" aria-label="'
            + label
            + '" data-message-index="'
            + str(index)
            + '">'
            '<header class="maivn-msg-header">' + header + "</header>"
            '<div class="maivn-msg-body">' + body + "</div>" + actions + "</article>"
        )

    def toggle_view(self, index, view, **event_args):
        """Switch one reply in place so the button keeps focus and the stream stays put."""
        if view not in ("rich", "structured") or not 0 <= index < len(self._rows):
            return
        row = self._rows[index]
        if "source" not in row or (view == "structured" and not row.get("structured")):
            return
        raw = not row.get(view + "_raw")
        row[view + "_raw"] = raw
        node = get_dom_node(self).querySelector('[data-message-index="' + str(index) + '"]')
        if node is None:
            return
        button = node.querySelector(".maivn-" + view + "-toggle")
        if button is None:
            return
        button.setAttribute("aria-pressed", "true" if raw else "false")
        if view == "structured":
            node.querySelector(".maivn-structured").setAttribute(
                "data-view", "raw" if raw else "tree"
            )
            button.textContent = "Tree" if raw else "Raw JSON"
        else:
            node.querySelector(".maivn-written").hidden = raw
            node.querySelector(".maivn-message-source").hidden = not raw
            button.textContent = "Rich" if raw else "Raw"

    def _action_button(self, name, index, content, cls="maivn-message-copy", title=""):
        title = title or {"retry": "Retry", "reuse": "Edit and send again"}.get(name, name)
        return (
            '<button type="button" class="'
            + cls
            + '" title="'
            + title
            + '" aria-label="'
            + title
            + '" '
            "onclick=\"anvil.call(this, 'message_action', '"
            + name
            + "', "
            + str(index)
            + ')">'
            + content
            + "</button>"
        )

    def _actions_html(self, index, row):
        role = row["role"]
        controls = ""
        if role == "user":
            if (row.get("text") or "").strip():
                controls = _COPY_USER + self._action_button("reuse", index, _REUSE_ICON)
        elif role == "assistant" and row.get("state") != "streaming" and "source" in row:
            text = row.get("source") or ""
            if text.strip():
                controls += _COPY + _view_button(index, "rich", row.get("rich_raw"))
            if row.get("structured"):
                controls += (
                    _view_button(index, "structured", row.get("structured_raw")) + _COPY_DATA
                )
            if index == self._latest_reply():
                controls += self._action_button("retry", index, _RETRY_ICON)
        if not controls:
            return ""
        return (
            '<div class="maivn-message-actions" role="group" aria-label="Message actions">'
            + controls
            + "</div>"
        )

    @staticmethod
    def _attachments_html(files):
        if not files:
            return ""
        items = ""
        for item in files:
            preview = (
                '<img src="' + escape_html(item["url"]) + '" alt="">'
                if item.get("url")
                else '<span class="maivn-file-icon">' + _FILE_ICON + "</span>"
            )
            items += (
                '<li class="maivn-attachment">'
                + preview
                + '<span class="maivn-file-name">'
                + escape_html(item["name"])
                + '</span><span class="maivn-file-size">'
                + escape_html(file_size(item.get("size")))
                + "</span></li>"
            )
        return '<ul class="maivn-message-files" aria-label="Attachments">' + items + "</ul>"

    def _files_html(self, index, files):
        if not files:
            return ""
        items = ""
        for position, item in enumerate(files):
            name = escape_html(str(item.get("filename") or "File"))
            meta = " · ".join(
                value
                for value in (
                    str(item.get("mime_type") or "").split("/")[-1].upper(),
                    file_size(item.get("size_bytes")),
                )
                if value
            )
            items += (
                '<li class="maivn-returned-file"><span class="maivn-file-icon">'
                + _FILE_ICON
                + '</span><span class="maivn-file-text"><span class="maivn-file-name">'
                + name
                + '</span><span class="maivn-file-size">'
                + escape_html(meta)
                + "</span></span>"
                '<button type="button" class="maivn-file-download" aria-label="Download '
                + name
                + "\" onclick=\"anvil.call(this, 'download_file', "
                + str(index)
                + ", "
                + str(position)
                + ')">'
                + _DOWNLOAD_ICON
                + "Download</button></li>"
            )
        return (
            '<section class="maivn-returned-files" aria-label="Files from this reply">'
            "<h4>Files</h4><ul>" + items + "</ul></section>"
        )

    def _details_html(self, details, activity, index):
        spent = duration(details.get("duration_ms"))
        usage = details.get("token_usage") or {}
        total = usage.get("total_tokens")
        if total is None and usage:
            total = (usage.get("input_tokens") or 0) + (usage.get("output_tokens") or 0)
        parts = [part for part in (spent, _count(total) + " tokens" if total else "") if part]
        if not parts and not activity:
            return ""
        rows = ""
        for key, name in (
            ("duration", "Duration"),
            ("total_tokens", "Tokens"),
            ("input_tokens", "Input"),
            ("output_tokens", "Output"),
            ("reasoning_tokens", "Reasoning"),
            ("cache_read_tokens", "Cache read"),
            ("cache_creation_tokens", "Cache write"),
        ):
            value = spent if key == "duration" else usage.get(key)
            if key == "total_tokens" and value is None:
                value = total
            if value in (None, "") or (key == "reasoning_tokens" and not value):
                continue
            shown = value if key == "duration" else _count(value)
            rows += "<div><dt>" + name + "</dt><dd>" + escape_html(str(shown)) + "</dd></div>"
        title = ("Done in " if spent else "") + " · ".join(parts)
        evidence = ""
        if activity:
            from ..ActivityFeed import render_evidence

            evidence = render_evidence(activity, "maivn-view-" + str(id(self)) + "-" + str(index))
            title += (" · " if title else "") + "Trace"
        return (
            '<details class="maivn-run-details" '
            "onkeydown=\"if(event.key==='Escape' &amp;&amp; this.open){"
            "event.preventDefault();event.stopPropagation();this.open=false;"
            "this.querySelector('summary').focus()}\"><summary>"
            + escape_html(title)
            + "</summary>"
            + ('<dl aria-label="Run details">' + rows + "</dl>" if rows else "")
            + evidence
            + "</details>"
        )

    def _render(self):
        node = get_dom_node(self).querySelector(".maivn-transcript")
        top = node.scrollTop if node is not None else 0
        follow = node is None or node.scrollHeight - top - node.clientHeight < 64
        rows = [self._row_html(index, row) for index, row in enumerate(self._rows)]
        if not rows and not self._processing:
            title = (
                f"<strong>{escape_html(self._empty_title)}</strong>" if self._empty_title else ""
            )
            rows.append(
                f'<div class="maivn-empty">{title}'
                f"<span>{escape_html(self._empty_message)}</span></div>"
            )
        if self._processing:
            rows.append(
                _PROCESSING.format(
                    label=escape_html(self._processing_label), elapsed=escape_html(self._elapsed)
                )
            )
        self.html = _CONTAINER.format(rows="".join(rows))
        node = get_dom_node(self).querySelector(".maivn-transcript")
        if node is not None:
            node.scrollTop = node.scrollHeight if follow else top
