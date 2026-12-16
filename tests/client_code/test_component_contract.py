from __future__ import annotations

import importlib
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
import yaml
from maivn_anvil_connector.components.Composer import Composer
from maivn_anvil_connector.components.InterruptPrompt import InterruptPrompt
from maivn_anvil_connector.components.MaivnChatPanel import MaivnChatPanel
from maivn_anvil_connector.components.MessageList import MessageList

ROOT = Path(__file__).resolve().parents[2] / "client_code" / "components"


def test_public_controls_share_the_maivn_designer_group():
    for template in ROOT.glob("*/form_template.yaml"):
        metadata = yaml.safe_load(template.read_text(encoding="utf-8"))
        assert metadata["custom_component"] is True, template.parent.name
        assert metadata["toolbox_item"]["group"] == "mAIvn", template.parent.name


def test_designer_metadata_matches_public_surface():
    expected = {
        "MaivnChatPanel": {
            "agent_key",
            "example",
            "demo",
            "show_badge",
            "allow_attachments",
            "empty_title",
            "empty_message",
        },
        "Composer": {"text", "placeholder", "allow_attachments"},
        "MessageList": {"empty_title", "empty_message"},
        "InterruptPrompt": {"spec"},
    }
    for name, names in expected.items():
        metadata = yaml.safe_load((ROOT / name / "form_template.yaml").read_text())
        assert {item["name"] for item in metadata["properties"]} == names
    for name, events in [
        ("Composer", {"send", "stop", "answer"}),
        ("InterruptPrompt", {"answer"}),
    ]:
        metadata = yaml.safe_load((ROOT / name / "form_template.yaml").read_text())
        assert {item["name"] for item in metadata["events"]} == events


def test_composer_event_snapshots_and_properties():
    composer: Any = Composer(text="draft", placeholder="Ask", allow_attachments=False)
    assert composer.text == "draft" and composer.placeholder == "Ask"
    assert not composer._loader.visible
    composer.allow_attachments = True
    composer.placeholder = "Type"
    composer.text = "next"
    assert composer._loader.visible and composer._text.placeholder == "Type"
    media = SimpleNamespace(name="file", length=1)
    composer._attachments = [media]
    events = []

    def capture(event, **kwargs):
        events.append((event, kwargs))
        if event == "x-send":
            composer.reset()

    composer.raise_event = capture
    composer._on_send()
    assert events == [("x-send", {}), ("send", {"text": "next", "attachments": [media]})]


def test_panel_properties_propagate_and_connection_change_guard():
    panel: Any = MaivnChatPanel(show_badge=False, allow_attachments=False, empty_title="Hello")
    assert not panel._badge.visible and not panel._composer.allow_attachments
    panel.show_badge = True
    panel.allow_attachments = True
    panel.empty_title = "Changed"
    panel.empty_message = "Ask"
    assert panel._badge.visible and panel._composer.allow_attachments
    assert panel._transcript.empty_title == "Changed" and "Ask" in panel._transcript.html
    panel.agent_key = "first"
    panel._session = object()
    with pytest.raises(ValueError):
        panel.agent_key = "second"
    with pytest.raises(ValueError):
        panel.demo = True
    assert panel.agent_key == "first" and not panel.demo


def test_transcript_setters_keep_rows_and_interrupt_rebuild_guard():
    transcript = MessageList(empty_title="Hi")
    transcript.empty_message = "Try"
    assert "Try" in transcript.html
    transcript.add_user("kept")
    transcript.empty_title = "New"
    assert "kept" in transcript.html
    prompt: Any = InterruptPrompt()
    prompt.spec = {"input_type": "boolean"}
    assert prompt._kind == "boolean"
    events = []
    prompt.raise_event = lambda event, **kwargs: events.append((event, kwargs))
    prompt._options[0][0].selected = True
    prompt._answer()
    assert events == [("x-answer", {"value": "yes"}), ("answer", {"value": "yes"})]
    prompt.set_submitting(True)
    with pytest.raises(ValueError):
        prompt.spec = {"input_type": "text"}
    assert prompt._kind == "boolean"


def test_property_setters_are_safe_during_template_initialization(monkeypatch):
    cases = [
        (Composer, {"text": "template", "placeholder": "Hint", "allow_attachments": False}),
        (MessageList, {"empty_title": "Template", "empty_message": "Hint"}),
        (InterruptPrompt, {"spec": {"input_type": "boolean"}}),
        (MaivnChatPanel, {"agent_key": "agent", "show_badge": False, "empty_title": "Hi"}),
    ]
    for cls, values in cases:
        original = cls.init_components

        def initialize(self, _original=original, _values=values, **properties):
            _original(self, **properties)
            for name, value in _values.items():
                setattr(self, name, value)

        with monkeypatch.context() as patch:
            patch.setattr(cls, "init_components", initialize)
            component = cls()
            for name, value in values.items():
                assert getattr(component, name) == value


def test_constructor_values_are_forwarded_to_template(monkeypatch):
    ActivityFeed = importlib.import_module(
        "maivn_anvil_connector.components.ActivityFeed"
    ).ActivityFeed

    cases = [
        (MaivnChatPanel, {"demo": True, "agent_key": "demo-agent", "show_badge": False}),
        (Composer, {"text": "draft", "placeholder": "Ask", "allow_attachments": False}),
        (MessageList, {"empty_title": "Title", "empty_message": "Hint"}),
        (InterruptPrompt, {"spec": {"input_type": "boolean"}}),
        (ActivityFeed, {"expanded": True}),
    ]
    for cls, supplied in cases:
        seen = {}
        original = cls.init_components

        def initialize(self, _original=original, _seen=seen, **properties):
            _seen.update(properties)
            _original(self, **properties)

        with monkeypatch.context() as patch:
            patch.setattr(cls, "init_components", initialize)
            component = cls(**supplied)
            for name, value in supplied.items():
                assert seen[name] == value
                assert getattr(component, name) == value
            if cls is MaivnChatPanel:
                assert component._transport is not None
