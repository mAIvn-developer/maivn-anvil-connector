# pyright: basic, reportMissingModuleSource=false
"""Collect a validated answer to a pending agent interrupt."""

from anvil import HtmlTemplate, Label, RadioButton, TextArea

from ...interrupt_controls import control_kind, default_options
from ...styles import ensure_styles
from ...ui import ENTER_SUBMIT, button
from ._anvil_designer import InterruptPromptTemplate


class _AnswerField(HtmlTemplate):
    def __init__(self, submit):
        super().__init__(
            html=(
                '<label class="maivn-interrupt-input" onkeydown="'
                + ENTER_SUBMIT
                + '"><span>Your response</span><span anvil-slot="input"></span></label>'
            )
        )
        self._submit_text = submit

    def submit_text(self, text="", **event_args):
        self._submit_text(text)


class InterruptPrompt(InterruptPromptTemplate):
    def __init__(self, spec=None, **properties):
        self._spec = spec or {}
        self._submitting = False
        self._ready = False
        self.init_components(spec=spec, **properties)
        ensure_styles(self)
        self._ready = True
        self._build()

    @property
    def spec(self):
        return self._spec

    @spec.setter
    def spec(self, value):
        if self._submitting:
            raise ValueError("Cannot change an interrupt while submitting")
        self._spec = value or {}
        if self._ready:
            self.clear()
            self._build()

    def _build(self):
        self.add_component(Label(text="Response needed to continue", role="maivn-interrupt-status"))
        self.add_component(
            Label(
                text=str(self._spec.get("prompt") or "Input required"),
                role="maivn-interrupt-prompt",
            )
        )
        self._kind = control_kind(self._spec.get("input_type"), self._spec.get("choices"))
        self._options = []
        self._input = None
        if self._kind in ("choice", "boolean"):
            choices = [
                (o["label"], str(o["value"]))
                for o in default_options(self._kind, self._spec.get("choices"))
            ]
            for label, value in choices:
                option = RadioButton(
                    text=label,
                    group_name="maivn-interrupt-" + str(id(self)),
                    role="maivn-interrupt-option",
                )
                self._options.append((option, value))
                self.add_component(option)
        else:
            self._input = TextArea(placeholder="Type your answer...")
            wrapper = _AnswerField(self._submit_text)
            wrapper.add_component(self._input, slot="input")
            self.add_component(wrapper)
        self._error = Label(text="", role="maivn-interrupt-error")
        self._error.visible = False
        self.add_component(self._error)
        self._submit = button("Send response", self._answer, role="maivn-interrupt-submit")
        self._submit.align = "right"
        self.add_component(self._submit)

    def set_submitting(self, submitting):
        self._submitting = submitting
        self._submit.enabled = not submitting
        self._submit.text = "Sending..." if submitting else "Send response"
        if self._input is not None:
            self._input.enabled = not submitting
        for option, _value in self._options:
            option.enabled = not submitting

    def show_error(self, message):
        self._error.text = message
        self._error.visible = True

    def _submit_text(self, text):
        self._input.text = text
        self._answer()

    def _answer(self, **event_args):
        if self._submitting:
            return
        if self._input is not None:
            value = self._input.text or ""
        else:
            value = next((value for option, value in self._options if option.selected), "")
        if not str(value).strip():
            self.show_error("Enter a response." if self._kind == "text" else "Choose a response.")
            return
        self._error.visible = False
        self._send(str(value))

    def _send(self, value):
        if not self._submitting:
            self.raise_event("x-answer", value=value)
            self.raise_event("answer", value=value)
