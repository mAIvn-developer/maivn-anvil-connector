# pyright: basic
"""One agent question, as the composer shows and answers it.

Skulpt-safe (no annotations/typing). Covers every control the server describes
(``server_code/interrupt_shape.py``), the way mAIvn Studio does: approve or deny,
yes or no, one choice with descriptions, several choices, an "Other" answer,
typed form fields, numbers, JSON, private answers and plain text.

Every answer leaves as a string; lists and forms as JSON, which the server parses
and checks against the question's schema.
"""

import json

from .interrupt_controls import control_kind, default_options
from .markdown import escape_html

_ROW_CONTROLS = ("boolean", "choice", "multi")
# Controls answered in the composer's own text field.
_FIELD_CONTROLS = ("text", "number", "integer", "json")


def _key(n):
    if n > 9:
        return ""
    return '<kbd aria-hidden="true">' + str(n) + "</kbd>"


class Question:
    def __init__(self, spec):
        spec = dict(spec or {})
        self.spec = spec
        control = spec.get("control") or control_kind(spec.get("input_type"), spec.get("choices"))
        if spec.get("is_private") and control in ("text", "number", "integer"):
            control = "secret"
        self.control = control
        options = spec.get("options")
        if not options and control in ("choice", "multi"):
            options = default_options(control, spec.get("choices"))
        if control == "boolean":
            options = default_options(control, None, spec.get("kind") == "tool_approval")
        self.options = list(options or [])
        self.allow_other = bool(spec.get("allow_other")) and control in ("choice", "multi")
        self.fields = list(spec.get("fields") or [])
        self.required = spec.get("required") is not False
        self.selected = None
        self.checked = []
        self.other = ""
        self.other_selected = False
        self.secret = ""
        self.values = {}

    # MARK: what the person did

    def choose(self, index):
        """Pick row ``index`` (the "Other" row is the one after the options)."""
        if self.control not in _ROW_CONTROLS:
            return False
        if self.allow_other and index == len(self.options):
            self.other_selected = True
            if self.control != "multi":
                self.selected = None
            return True
        if not 0 <= index < len(self.options):
            return False
        if self.control == "multi":
            if index in self.checked:
                self.checked.remove(index)
            else:
                self.checked.append(index)
        else:
            self.selected = index
            self.other_selected = False
        return True

    def set_other(self, value):
        self.other = value or ""
        self.other_selected = bool(self.other.strip()) or self.other_selected
        if self.control == "choice" and self.other_selected:
            self.selected = None

    def set_field(self, name, value):
        self.values[str(name)] = value

    def set_secret(self, value):
        self.secret = value or ""

    @property
    def uses_text_field(self):
        return self.control in _FIELD_CONTROLS

    # MARK: the answer

    def answer(self, text=""):
        """Return ``(value, error)``; exactly one of them is set."""
        control = self.control
        if control in ("boolean", "choice"):
            if self.other_selected and self.other.strip():
                return self.other.strip(), None
            if self.selected is None:
                return None, "Choose an answer."
            return str(self.options[self.selected]["value"]), None
        if control == "multi":
            chosen = [self.options[i]["value"] for i in sorted(self.checked)]
            if self.other_selected and self.other.strip():
                chosen.append(self.other.strip())
            if not chosen and self.required:
                return None, "Choose at least one answer."
            return json.dumps(chosen), None
        if control == "form":
            return self._form_answer()
        if control == "secret":
            if not self.secret.strip() and self.required:
                return None, "Type an answer to continue."
            return self.secret, None
        text = text or ""
        if not text.strip():
            return (None, "Type an answer to continue.") if self.required else ("", None)
        if control in ("number", "integer"):
            return self._number(text.strip())
        if control == "json":
            try:
                json.loads(text)
            except ValueError:
                return None, 'Enter valid JSON, for example {"name": "value"}.'
        return text, None

    def _number(self, text):
        try:
            value = int(text) if self.control == "integer" else float(text)
        except ValueError:
            return None, "Enter a whole number." if self.control == "integer" else "Enter a number."
        low, high = self.spec.get("minimum"), self.spec.get("maximum")
        if low is not None and value < low or high is not None and value > high:
            if high is None:
                return None, "Enter a number of at least " + str(low) + "."
            if low is None:
                return None, "Enter a number of at most " + str(high) + "."
            return None, "Enter a number from " + str(low) + " to " + str(high) + "."
        return text, None

    def _form_answer(self):
        result = {}
        for field in self.fields:
            name, kind = field["name"], field.get("type")
            raw = self.values.get(name)
            if kind == "boolean":
                result[name] = raw in (True, "true")
                continue
            if kind == "choice" and raw is not None:
                result[name] = raw
                continue
            raw = "" if raw is None else str(raw).strip()
            if not raw:
                if field.get("required"):
                    return None, field.get("label", name) + " is required."
                continue
            if kind in ("integer", "number"):
                try:
                    result[name] = int(raw) if kind == "integer" else float(raw)
                except ValueError:
                    return None, field.get("label", name) + " must be a number."
            else:
                result[name] = raw
        return json.dumps(result), None

    def ready(self, text=""):
        """Whether Send can be pressed; the full check happens in ``answer``."""
        if self.control in ("boolean", "choice"):
            return self.selected is not None or bool(self.other_selected and self.other.strip())
        if self.control == "multi":
            return bool(self.checked) or bool(self.other.strip()) or not self.required
        if self.control == "form":
            return all(self._field_ready(field) for field in self.fields if field.get("required"))
        if self.control == "secret":
            return bool(self.secret.strip()) or not self.required
        return bool((text or "").strip()) or not self.required

    def _field_ready(self, field):
        kind, value = field.get("type"), self.values.get(field["name"])
        if kind == "choice":
            return value is not None
        return kind == "boolean" or (value is not None and bool(str(value).strip()))

    # MARK: presentation

    def placeholder(self):
        return {
            "number": "Enter a number...",
            "integer": "Enter a whole number...",
            "json": "Enter JSON...",
        }.get(self.control, "Type your answer...")

    def hint(self):
        rows = len(self.options) + (1 if self.allow_other else 0)
        if self.control in _ROW_CONTROLS and rows:
            span = "1" if rows == 1 else "1–" + str(min(rows, 9))
            verb = "to toggle" if self.control == "multi" else "to choose"
            return "Press " + span + " " + verb
        if self.control == "form":
            return "Fill in the fields, then send"
        if self.control == "secret":
            return "Hidden as you type · the transcript shows only that you answered"
        if self.control == "json":
            return "Ctrl or ⌘ + Enter to submit · Enter for a new line"
        if self.control == "text":
            return "Enter to submit · Shift + Enter for a new line"
        return "Enter to send your answer"

    def render(self, answering=False, error=""):
        spec = self.spec
        label = spec.get("header") or (
            "Approval needed"
            if spec.get("kind") == "tool_approval"
            else "The agent needs your answer"
        )
        if answering:
            label = "Sending your answer…"
        badge = (
            '<span class="maivn-question-badge">Agent generated</span>'
            if spec.get("prompt_source") == "agent_generated"
            else ""
        )
        explanation = (
            '<p class="maivn-question-explanation">' + escape_html(spec["explanation"]) + "</p>"
            if spec.get("explanation")
            else ""
        )
        body = ""
        disabled = " disabled" if answering else ""
        if self.control in _ROW_CONTROLS:
            body = self._render_rows(disabled)
        elif self.control == "form":
            body = self._render_form(disabled)
        elif self.control == "secret":
            body = (
                '<input type="password" class="maivn-question-input" autocomplete="off" '
                'aria-label="Your answer" placeholder="Type your answer" value="'
                + escape_html(self.secret)
                + '"'
                + disabled
                + " oninput=\"anvil.call(this, 'secret_changed', this.value)\">"
            )
        problem = (
            '<p class="maivn-question-error" role="alert">' + escape_html(error) + "</p>"
            if error
            else ""
        )
        return (
            '<div class="maivn-question" data-control="' + escape_html(self.control) + '">'
            '<div class="maivn-question-head"><span class="maivn-question-label">'
            + escape_html(label)
            + "</span>"
            + badge
            + '<button type="button" class="maivn-question-stop" '
            "onclick=\"anvil.call(this, 'stop_run')\">Stop run</button></div>"
            '<p class="maivn-question-text" id="maivn-prompt-'
            + str(id(self))
            + '">'
            + escape_html(str(spec.get("prompt") or "Input required"))
            + "</p>"
            + explanation
            + body
            + problem
            + "</div>"
        )

    def _render_rows(self, disabled):
        multi = self.control == "multi"
        rows = ""
        for index, option in enumerate(self.options):
            on = index in self.checked if multi else index == self.selected
            reachable = multi or on or (self.selected is None and index == 0)
            description = option.get("description")
            rows += (
                '<button type="button" class="maivn-question-option" role="'
                + ("checkbox" if multi else "radio")
                + '" aria-checked="'
                + ("true" if on else "false")
                + '" tabindex="'
                + ("0" if reachable else "-1")
                + '"'
                + disabled
                + " onclick=\"anvil.call(this, 'choose_option', "
                + str(index)
                + ')">'
                + _key(index + 1)
                + '<span class="maivn-question-option-text"><span>'
                + escape_html(str(option.get("label")))
                + "</span>"
                + (
                    '<span class="maivn-question-option-detail">'
                    + escape_html(str(description))
                    + "</span>"
                    if description
                    else ""
                )
                + "</span></button>"
            )
        if self.allow_other:
            index = len(self.options)
            rows += (
                '<label class="maivn-question-other" data-selected="'
                + ("true" if self.other_selected else "false")
                + '">'
                + _key(index + 1)
                + '<input type="text" class="maivn-question-input" autocomplete="off" '
                'placeholder="Other: type your own answer" aria-label="Other answer" value="'
                + escape_html(self.other)
                + '"'
                + disabled
                + " onfocus=\"anvil.call(this, 'choose_option', "
                + str(index)
                + ')" oninput="anvil.call(this, \'other_changed\', this.value)"></label>'
            )
        role = "group" if multi else "radiogroup"
        return (
            '<div class="maivn-question-options" role="'
            + role
            + '" aria-label="Answers" aria-labelledby="maivn-prompt-'
            + str(id(self))
            + '">'
            + rows
            + "</div>"
        )

    def _render_form(self, disabled):
        out = ""
        for field in self.fields:
            name = escape_html(field["name"])
            label = escape_html(field.get("label") or field["name"])
            value = self.values.get(field["name"])
            kind = field.get("type")
            call = "anvil.call(this, 'field_changed', this.dataset.name, "
            if kind == "boolean":
                control = (
                    '<input type="checkbox" data-name="'
                    + name
                    + '"'
                    + (" checked" if value in (True, "true") else "")
                    + disabled
                    + ' onchange="'
                    + call
                    + "this.checked ? 'true' : 'false')\">"
                )
            elif kind == "choice":
                choices = "".join(
                    '<option value="'
                    + escape_html(json.dumps(c))
                    + '"'
                    + (" selected" if value == c else "")
                    + ">"
                    + escape_html(str(c))
                    + "</option>"
                    for c in field.get("choices") or []
                )
                control = (
                    '<select class="maivn-question-input" data-name="'
                    + name
                    + '"'
                    + disabled
                    + ' onchange="'
                    + call
                    + 'this.selectedIndex ? JSON.parse(this.value) : null)">'
                    + '<option value="">Choose…</option>'
                    + choices
                    + "</select>"
                )
            else:
                kind_attr = ' type="number"' if kind in ("integer", "number") else ' type="text"'
                step = (
                    ' step="1"' if kind == "integer" else ' step="any"' if kind == "number" else ""
                )
                control = (
                    '<input class="maivn-question-input" autocomplete="off" data-name="'
                    + name
                    + '"'
                    + kind_attr
                    + step
                    + ' value="'
                    + escape_html("" if value is None else str(value))
                    + '"'
                    + disabled
                    + ' oninput="'
                    + call
                    + 'this.value)">'
                )
            detail = (
                '<span class="maivn-question-field-detail">'
                + escape_html(field["description"])
                + "</span>"
                if field.get("description")
                else ""
            )
            out += (
                '<label class="maivn-question-field'
                + (" is-check" if kind == "boolean" else "")
                + '">'
                '<span class="maivn-question-field-label">'
                + label
                + (' <span aria-hidden="true">*</span>' if field.get("required") else "")
                + "</span>"
                + control
                + detail
                + "</label>"
            )
        return '<div class="maivn-question-form">' + out + "</div>"
