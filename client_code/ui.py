# pyright: basic
"""Tiny Skulpt-safe UI helpers shared by the showcase forms and components."""

from anvil import Button

# Enter in a multi-line field sends it and Shift+Enter adds a line, handled in the browser so
# the newline is cancelled synchronously. For an ``onkeydown`` attribute whose component has a
# ``submit_text`` method.
ENTER_SUBMIT = (
    "if(event.target.tagName === 'TEXTAREA' &amp;&amp; "
    "event.key === 'Enter' &amp;&amp; !event.shiftKey &amp;&amp; "
    "!event.isComposing &amp;&amp; event.keyCode !== 229 &amp;&amp; "
    "!event.defaultPrevented &amp;&amp; !event.altKey &amp;&amp; "
    "((event.ctrlKey || event.metaKey) === (this.dataset.answer === 'json'))) {"
    "if(event.repeat){event.preventDefault();return;}"
    "event.preventDefault(); anvil.call(this, 'submit_text', event.target.value);}"
)


def button(text, on_click, role=None, align=None):
    """Build a Button wired to a click handler.

    Anvil component constructors accept only properties; event handlers must be
    attached via ``set_event_handler``.
    """
    btn = (
        Button(text=text, role=role) if align is None else Button(text=text, role=role, align=align)
    )
    btn.set_event_handler("click", on_click)
    return btn


def file_size(size):
    """``size`` bytes as a short label such as ``2.0 KB``; empty if it is not a number."""
    if not isinstance(size, (int, float)):
        return ""
    if size < 1024:
        return str(int(size)) + " B"
    if size < 1024 * 1024:
        return str(round(size / 1024.0, 1)) + " KB"
    return str(round(size / (1024.0 * 1024), 1)) + " MB"
