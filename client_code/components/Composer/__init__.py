# pyright: basic, reportMissingModuleSource=false
"""Native message input with removable attachments and keyboard submission.

When an agent asks a question mid-run, the composer changes shape in place, as
Studio's does: the question and its answers appear inside the field, and the
same send button submits the answer. It never moves from the bottom.
"""

import anvil.js
from anvil import FileLoader, FlowPanel, HtmlTemplate, Label, TextArea

from ...question import Question
from ...styles import ensure_styles
from ...ui import ENTER_SUBMIT, button, file_size
from ._anvil_designer import ComposerTemplate

# Handle keydown in the browser so the newline is cancelled synchronously. While
# a question with choices is open, number keys pick a row, as in Studio.
_LAYOUT = (
    '<div class="maivn-composer" role="region" aria-label="Message composer" data-mode="message" '
    "oninput=\"if(event.target.tagName === 'TEXTAREA') {"
    "if(!CSS.supports('field-sizing','content')){event.target.style.height='0px'; "
    "event.target.style.height=Math.min(event.target.scrollHeight,180)+'px';} "
    "anvil.call(this, 'input_changed', event.target.value);}\" "
    'onkeydown="'
    + ENTER_SUBMIT
    + " if(event.defaultPrevented || event.repeat || event.isComposing || event.keyCode===229 "
    "|| event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return; "
    "if(event.target.tagName === 'INPUT' &amp;&amp; event.target.type !== 'checkbox' "
    "&amp;&amp; event.key === 'Enter') {"
    "event.preventDefault(); anvil.call(this, 'submit_answer');} "
    "else if(this.dataset.mode === 'choice' "
    "&amp;&amp; !/^(TEXTAREA|INPUT|SELECT)$/.test(event.target.tagName) "
    "&amp;&amp; !event.target.isContentEditable){"
    "const opts=Array.from(this.querySelectorAll('.maivn-question-option:not(:disabled)'));"
    "const other=this.querySelector('.maivn-question-other input:not(:disabled)');"
    "const i=opts.indexOf(event.target);let n=-1;"
    "if(/^[1-9]$/.test(event.key)){n=Number(event.key)-1;}"
    "else if(i!==-1){switch(event.key){"
    "case 'ArrowDown':case 'ArrowRight':n=(i+1)%opts.length;break;"
    "case 'ArrowUp':case 'ArrowLeft':n=(i+opts.length-1)%opts.length;break;"
    "case 'Home':n=0;break;case 'End':n=opts.length-1;break;default:return;}"
    "if(event.target.getAttribute('role')==='checkbox'){"
    "event.preventDefault();opts[n].focus();return;}}"
    "if(opts[n]){event.preventDefault();opts[n].click();}"
    'else if(other &amp;&amp; n===opts.length){event.preventDefault();other.focus();}}">'
    '<div class="maivn-composer-attachments" anvil-slot="attachments"></div>'
    # A strip attached to the top edge of the field, for what belongs with the box
    # (the chat panel docks its activity here). It sits directly above the field.
    '<div class="maivn-composer-dock" anvil-slot="dock"></div>'
    # The field holds the send control, while attachments and the keyboard hint
    # appear below it.
    '<div class="maivn-composer-field">'
    '<div class="maivn-composer-question" anvil-slot="question"></div>'
    '<label class="maivn-composer-grow"><span class="maivn-input-label">Message</span>'
    '<span anvil-slot="input"></span></label>'
    '<div class="maivn-composer-send-slot" anvil-slot="actions-right"></div></div>'
    '<div class="maivn-composer-actions">'
    '<div class="maivn-composer-actions-left" anvil-slot="actions-left"></div></div>'
    "</div>"
)

_MESSAGE_HINT = "Enter to send · Shift+Enter for a new line"


class _Question(HtmlTemplate):
    """The question strip; its buttons call back into the composer."""

    def __init__(self, composer):
        super().__init__(html="")
        self._composer = composer

    def choose_option(self, index=0, **event_args):
        self._composer.choose_option(index)

    def other_changed(self, value="", **event_args):
        self._composer.other_changed(value)

    def field_changed(self, name="", value="", **event_args):
        self._composer.field_changed(name, value)

    def secret_changed(self, value="", **event_args):
        self._composer.secret_changed(value)

    def stop_run(self, **event_args):
        self._composer.stop_run()


class Composer(ComposerTemplate):
    def __init__(
        self, allow_attachments=True, text="", placeholder="Send a message...", **properties
    ):
        self._allow_attachments = bool(allow_attachments)
        self._initial_text = text or ""
        self._placeholder = placeholder or ""
        self._text = None
        self._loader = None
        self.init_components(
            allow_attachments=allow_attachments, text=text, placeholder=placeholder, **properties
        )
        ensure_styles(self)
        self.html = _LAYOUT
        self._busy = False
        self._shown = False
        self._return_focus = False
        self._attachments = []
        self._question = None
        self._answering = False
        self._question_error = ""
        self._draft = ""
        self._text = TextArea(
            placeholder=self._placeholder, text=self._initial_text, role="maivn-composer-input"
        )
        self._loader = FileLoader(multiple=True, role="maivn-composer-files")
        self._loader.text = "Attach files"
        self._loader.icon = "fa:paperclip"
        self._loader.icon_align = "left"
        self._loader.set_event_handler("change", self._on_files)
        self._chips = FlowPanel(role="maivn-composer-chip-list")
        self._strip = _Question(self)
        self._strip.visible = False
        self._send = button("Send", self._on_send, role="maivn-composer-send")
        self._send.icon = "fa:arrow-up"
        self._send.icon_align = "left"
        self._hint = Label(text=_MESSAGE_HINT, role="maivn-composer-hint")
        self.add_component(self._chips, slot="attachments")
        self.add_component(self._strip, slot="question")
        self.add_component(self._text, slot="input")
        self.add_component(self._loader, slot="actions-left")
        self._loader.visible = self._allow_attachments
        self.add_component(self._hint, slot="actions-left")
        self.add_component(self._send, slot="actions-right")
        self.set_event_handler("show", self._on_show)
        self._refresh()

    @property
    def text(self):
        return (self._text.text or "") if self._text is not None else self._initial_text

    @text.setter
    def text(self, value):
        self.set_text(value)

    @property
    def allow_attachments(self):
        return self._allow_attachments

    @allow_attachments.setter
    def allow_attachments(self, value):
        self._allow_attachments = bool(value)
        if self._loader is not None:
            self._loader.visible = self._allow_attachments and self._question is None

    @property
    def placeholder(self):
        return self._placeholder

    @placeholder.setter
    def placeholder(self, value):
        self._placeholder = value or ""
        if self._text is not None and self._question is None:
            self._text.placeholder = self._placeholder

    @property
    def attachments(self):
        return list(self._attachments)

    @property
    def question(self):
        """The open question's spec, or ``None``."""
        return self._question.spec if self._question is not None else None

    def set_text(self, text):
        self._initial_text = text or ""
        if self._text is None:
            return
        self._text.text = self._initial_text
        self._refresh()
        self._resize()

    def focus_message(self):
        if self._shown and not self._busy and self._question is None:
            self._text.focus()

    def reset(self):
        self._text.text = ""
        self._clear_attachments()
        self._refresh()
        self._resize()

    def clear_sent(self, text):
        """A suspended server call can finish after the host has set a new draft."""
        if self.text == text:
            self.reset()
        else:
            self._clear_attachments()
            self._refresh()

    def _clear_attachments(self):
        self._attachments = []
        self._loader.clear()
        self._render_attachments()

    def set_busy(self, busy):
        if busy and not self._busy and self._shown:
            root = anvil.js.get_dom_node(self)
            self._return_focus = root.querySelector(":focus") is not None
        self._busy = bool(busy)
        self._render_attachments()
        self._present()
        if not busy:
            self._restore_focus()
            self._return_focus = False

    def _restore_focus(self):
        # Disabling the editor drops keyboard focus. Keep it with this conversation
        # only when the user started here and hasn't moved to another control.
        if not self._shown or not self._return_focus:
            return
        root = anvil.js.get_dom_node(self)
        window = anvil.js.window
        active = window.document.querySelector(":focus")
        if active is not None and not root.contains(active):
            self._return_focus = False
            return
        if window.matchMedia("(pointer: coarse)").matches:
            return  # Don't summon a phone keyboard when a response arrives.
        if self._question is None or self._question.uses_text_field:
            self._text.focus()
        else:
            first = root.querySelector(
                '.maivn-question-option[tabindex="0"], .maivn-question :is(input,select)'
            )
            if first is not None:
                first.focus()

    # MARK: questions from the agent

    def ask(self, spec):
        """Turn the field into the answer control for ``spec``.

        ``spec`` is the question the server describes: ``prompt`` and ``control``
        (boolean, choice, multi, form, number, integer, json, secret or text), with
        ``options``, ``allow_other``, ``fields``, ``header`` and ``explanation`` when the
        agent supplied them. A bare ``input_type`` and ``choices`` also work.
        """
        if self._question is None:
            self._draft = self.text  # Kept for the person's next message.
        self._question = Question(spec)
        self._answering = False
        self._question_error = ""
        self._text.text = ""
        self._render_question()
        self._present()
        self._resize()
        self._restore_focus()

    def clear_question(self):
        """Return to an ordinary message box, restoring the person's draft."""
        if self._question is None:
            return
        self._question = None
        self._answering = False
        self._question_error = ""
        self._text.text = self._draft
        self._draft = ""
        self._render_question()
        self._present()
        self._resize()

    def set_answering(self, answering):
        """Lock the answer while it is being sent."""
        self._answering = bool(answering)
        self._render_question()
        self._present()

    def show_question_error(self, message):
        self._question_error = message or ""
        self._render_question()

    def choose_option(self, index=0, **event_args):
        if self._question is None or self._answering:
            return
        index = int(index)
        if self._question.choose(index):
            self._question_error = ""
            if self._shown and index == len(self._question.options):
                # Focus selected Other. Replacing its input would drop the caret.
                root = anvil.js.get_dom_node(self._strip)
                other = root.querySelector(".maivn-question-other")
                if other is not None:
                    other.setAttribute("data-selected", "true")
                selected = root.querySelector('[role="radio"][aria-checked="true"]')
                if selected is not None:
                    selected.setAttribute("aria-checked", "false")
            else:
                self._render_question()
                if self._shown:
                    root = anvil.js.get_dom_node(self._strip)
                    option = root.querySelector(
                        ".maivn-question-option:nth-child(" + str(index + 1) + ")"
                    )
                    if option is not None:
                        option.focus()
            self._refresh()

    def other_changed(self, value="", **event_args):
        # No redraw while typing, so the field keeps focus and caret.
        if self._question is not None:
            self._question.set_other(value)
            self._refresh()

    def field_changed(self, name="", value="", **event_args):
        if self._question is not None:
            self._question.set_field(name, value)
            self._refresh()

    def secret_changed(self, value="", **event_args):
        if self._question is not None:
            self._question.set_secret(value)
            self._refresh()

    def submit_answer(self, **event_args):
        if self._question is not None:
            self._submit_answer()

    def stop_run(self, **event_args):
        self.raise_event("x-stop")
        self.raise_event("stop")

    def _submit_answer(self):
        if self._answering:
            return
        value, error = self._question.answer(self.text)
        if error:
            self.show_question_error(error)
            return
        self.raise_event("x-answer", value=value)
        self.raise_event("answer", value=value)

    def _render_question(self):
        root = None
        if self._shown:
            root = anvil.js.get_dom_node(self).querySelector(".maivn-composer")
        mode = "message"
        if self._question is not None:
            mode = "text" if self._question.uses_text_field else "choice"
        if root is not None:
            root.setAttribute("data-mode", mode)
            root.setAttribute("data-answer", self._question.control if self._question else "")
        if self._question is None:
            self._strip.visible = False
            self._strip.html = ""
            return
        self._strip.visible = True
        self._strip.html = self._question.render(self._answering, self._question_error)

    # MARK: presentation

    def _present(self):
        asking = self._question is not None
        stopping = self._busy and not asking
        self._text.enabled = (not self._busy or asking) and not self._answering
        self._text.placeholder = self._question.placeholder() if asking else self._placeholder
        self._loader.visible = self._allow_attachments and not asking
        self._loader.enabled = not self._busy
        self._send.text = "Stop" if stopping else "Send"
        self._send.icon = "fa:stop" if stopping else "fa:arrow-up"
        self._send.role = "maivn-composer-stop" if stopping else "maivn-composer-send"
        self._hint.text = self._question.hint() if asking else _MESSAGE_HINT
        self._refresh()
        self._label_send_button()

    def _on_show(self, **event_args):
        self._shown = True
        self._resize()
        self._render_question()
        self._label_send_button()

    def _label_send_button(self):
        if not self._shown:
            return
        node = anvil.js.get_dom_node(self._send)
        control = node.querySelector("button")
        if control:
            if self._question is not None:
                label = "Submit answer"
            else:
                label = "Stop response" if self._busy else "Send message"
            # The control shows an icon only, so the label is also its tooltip.
            control.setAttribute("aria-label", label)
            control.setAttribute("title", label)
            icon = control.querySelector("i")
            if icon:
                icon.setAttribute("aria-hidden", "true")

    def _resize(self):
        if not self._shown:
            return
        node = anvil.js.get_dom_node(self._text)
        # Anvil renders a TextArea as the <textarea> itself, with no wrapper to search.
        textarea = node if getattr(node, "tagName", "") == "TEXTAREA" else None
        if textarea is None:
            textarea = node.querySelector("textarea")
        if textarea:
            question = self._question
            control = question.control if question else ""
            if getattr(textarea, "setAttribute", None):
                textarea.setAttribute("rows", "1")
                textarea.setAttribute("enterkeyhint", "enter" if control == "json" else "send")
                textarea.setAttribute(
                    "inputmode", {"integer": "numeric", "number": "decimal"}.get(control, "text")
                )
                if question and question.uses_text_field:
                    textarea.setAttribute("aria-labelledby", "maivn-prompt-" + str(id(question)))
                else:
                    textarea.removeAttribute("aria-labelledby")
                if anvil.js.window.CSS.supports("field-sizing", "content"):
                    textarea.style.height = "auto"
                    return
            # Measure from zero so one line stays one line; "auto" reports two rows.
            textarea.style.height = "0px"
            textarea.style.height = str(min(textarea.scrollHeight, 180)) + "px"

    def _refresh(self, text=None):
        if text is None:
            text = self.text
        if self._question is not None:
            self._send.enabled = self._question.ready(text) and not self._answering
        else:
            self._send.enabled = self._busy or bool(text.strip() or self._attachments)

    def input_changed(self, text="", **event_args):
        if self._question_error and self._question is not None:
            self._question_error = ""
            self._render_question()
        self._refresh(text)

    def submit_text(self, text="", **event_args):
        if self._question is not None:
            if self._question.uses_text_field:
                self._text.text = text
                self._submit_answer()
            return
        if self._busy:
            return
        self._text.text = text
        self._on_send()

    def _on_send(self, **event_args):
        if self._question is not None:
            self._submit_answer()
        elif self._busy:
            self.stop_run()
        elif self.text.strip() or self._attachments:
            text, attachments = self.text, self.attachments
            self.raise_event("x-send")
            self.raise_event("send", text=text, attachments=attachments)

    def _on_files(self, **event_args):
        if self._busy:
            return
        self._attachments.extend(self._loader.files or [])
        self._loader.clear()
        self._render_attachments()
        self._refresh()

    def _remove_attachment(self, index):
        if self._busy or index < 0 or index >= len(self._attachments):
            return
        self._attachments.pop(index)
        self._render_attachments()
        self._refresh()

    def _render_attachments(self):
        self._chips.clear()
        self._chips.visible = bool(self._attachments)
        for index, media in enumerate(self._attachments):
            chip = FlowPanel(role="maivn-composer-chip")
            name = media.name or "Attachment"
            chip.add_component(Label(text=name, role="maivn-composer-chip-name"))
            chip.add_component(Label(text=file_size(media.length), role="maivn-composer-chip-size"))
            remove = button(
                "Remove " + name,
                lambda index=index, **event_args: self._remove_attachment(index),
                role="maivn-composer-chip-remove",
            )
            remove.enabled = not self._busy
            chip.add_component(remove)
            self._chips.add_component(chip)
