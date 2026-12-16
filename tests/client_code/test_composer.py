from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from maivn_anvil_connector.components.Composer import Composer


def test_readiness_and_busy_guard():
    composer: Any = Composer()
    sent = []
    composer.raise_event = lambda event, **kwargs: sent.append(event)
    assert not composer._send.enabled
    composer.set_text("  hello  ")
    assert composer._send.enabled
    composer.set_busy(True)
    assert composer._send.enabled
    assert composer._send.text == "Stop"
    composer.submit_text("hello")
    assert sent == []
    composer._on_send()
    assert sent == ["x-stop", "stop"]
    composer.set_busy(False)
    assert composer._send.text == "Send"
    composer.submit_text("hello")
    assert sent == ["x-stop", "stop", "x-send", "send"]
    composer.reset()
    assert not composer._send.enabled


def test_keyboard_handler_blocks_plain_enter_but_preserves_composition_and_shift():
    composer: Any = Composer()
    assert "!event.shiftKey" in composer.html
    assert "!event.isComposing" in composer.html
    assert "event.keyCode !== 229" in composer.html
    assert "event.preventDefault(); anvil.call(this, 'submit_text'" in composer.html


def test_json_uses_modified_enter_and_choice_shortcuts_respect_editing():
    composer: Any = Composer()
    composer.ask({"control": "json", "prompt": "Provide data"})
    assert "Ctrl" in composer._hint.text and "Enter" in composer._hint.text
    assert "event.metaKey" in composer.html and "event.ctrlKey" in composer.html
    assert "event.defaultPrevented" in composer.html and "event.repeat" in composer.html
    composer.ask({"control": "choice", "choices": ["A", "B"], "allow_other": True})
    assert "ArrowDown" in composer.html and "ArrowUp" in composer.html
    assert 'tabindex="0"' in composer._strip.html
    assert 'tabindex="-1"' in composer._strip.html
    composer.choose_option(1)
    assert composer._question.selected == 1
    composer.choose_option(2)
    composer.other_changed("An alternative")
    assert composer._question.answer() == ("An alternative", None)


def test_only_restore_focus_if_the_user_stayed_in_the_composer(monkeypatch):
    import anvil.js

    composer: Any = Composer()
    editor = object()
    active = editor
    root = SimpleNamespace(
        querySelector=lambda selector: (
            editor if selector == ":focus" and active is editor else None
        ),
        contains=lambda node: node is editor,
    )
    monkeypatch.setattr(anvil.js, "get_dom_node", lambda component: root)
    document = SimpleNamespace(querySelector=lambda selector: active)
    monkeypatch.setattr(anvil.js.window, "document", document, raising=False)
    monkeypatch.setattr(
        anvil.js.window, "matchMedia", lambda query: SimpleNamespace(matches=False), raising=False
    )
    focused = []
    composer._text.focus = lambda: focused.append(True)
    composer._shown = True
    composer.set_busy(True)
    active = None
    composer.set_busy(False)
    assert focused == [True]
    active = editor
    composer.set_busy(True)
    active = object()  # Focus has moved to another panel.
    composer.set_busy(False)
    assert focused == [True]


def test_attachments_accumulate_remove_and_reset():
    composer: Any = Composer()
    composer._loader.clear = lambda: setattr(composer._loader, "files", [])
    first = SimpleNamespace(name="one.txt", length=12)
    second = SimpleNamespace(name="two.txt", length=2048)
    composer._loader.files = [first]
    composer._on_files()
    composer._loader.files = [second]
    composer._on_files()
    assert composer.attachments == [first, second]
    assert composer._send.enabled
    composer._remove_attachment(0)
    assert composer.attachments == [second]
    composer.set_busy(True)
    composer._remove_attachment(0)
    assert composer.attachments == [second]
    composer.set_busy(False)
    composer.reset()
    assert composer.attachments == []
    assert not composer._send.enabled


def test_programmatic_text_resizes_after_show(monkeypatch):
    import anvil.js

    textarea = SimpleNamespace(style=SimpleNamespace(height=""), scrollHeight=230)
    node = SimpleNamespace(
        querySelector=lambda selector: textarea if selector == "textarea" else None,
        classList=SimpleNamespace(add=lambda value: None),
    )
    monkeypatch.setattr(anvil.js, "get_dom_node", lambda component: node)
    composer: Any = Composer()
    composer.set_text("draft")
    composer._on_show()
    assert textarea.style.height == "180px"
    textarea.scrollHeight = 42
    composer.reset()
    assert textarea.style.height == "42px"
