from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from maivn_anvil_connector.components.PromptSuggestions import PromptSuggestions
from maivn_anvil_connector.components.RunStatus import RunStatus
from maivn_anvil_connector.components.SourceList import SourceList
from maivn_anvil_connector.components.UsageSummary import UsageSummary

ROOT = Path(__file__).resolve().parents[2] / "client_code" / "components"


@pytest.mark.parametrize(
    ("cls", "properties", "events"),
    [
        (RunStatus, {"status", "detail"}, set()),
        (PromptSuggestions, {"suggestions"}, {"suggestion"}),
        (SourceList, {"sources"}, {"source"}),
        (UsageSummary, {"usage"}, set()),
    ],
)
def test_designer_contract(cls: Any, properties: set[str], events: set[str]) -> None:
    metadata = yaml.safe_load((ROOT / cls.__name__ / "form_template.yaml").read_text())
    assert {p["name"] for p in metadata["properties"]} == properties
    assert {event["name"] for event in metadata.get("events", [])} == events


def test_property_refresh_and_empty_states(monkeypatch: pytest.MonkeyPatch) -> None:
    for cls, prop, value, expected in [
        (RunStatus, "detail", "<working>", "<working>"),
        (PromptSuggestions, "suggestions", ["<ask>"], "<ask>"),
        (SourceList, "sources", [{"title": "<source>"}], "<source>"),
        (UsageSummary, "usage", {"total_tokens": 0}, "Total tokens: 0"),
    ]:
        children: list[Any] = []
        monkeypatch.setattr(
            cls, "add_component", lambda self, item, children=children: children.append(item)
        )
        monkeypatch.setattr(cls, "clear", lambda self, children=children: children.clear())
        component: Any = cls()
        assert children
        setattr(component, prop, value)
        assert expected in [child.text for child in children]


def test_selection_events_have_independent_source_snapshot() -> None:
    prompts: Any = PromptSuggestions(suggestions=["Ask"])
    events: list[Any] = []
    prompts.raise_event = lambda name, **args: events.append((name, args))
    prompts._select("Ask")()
    assert events == [("x-suggestion", {"text": "Ask"}), ("suggestion", {"text": "Ask"})]
    sources: Any = SourceList(sources=[{"title": "Example"}])
    events.clear()

    def capture(name: str, **args: Any) -> None:
        events.append((name, dict(args["source"])))
        args["source"]["title"] = "changed"

    sources.raise_event = capture
    sources._select({"title": "Example"})()
    assert events == [("x-source", {"title": "Example"}), ("source", {"title": "Example"})]


def test_single_items_and_incomplete_designer_bindings() -> None:
    prompts = PromptSuggestions(suggestions="One question")
    assert prompts.suggestions == ["One question"]
    prompts.suggestions = [None, " ", "Next"]
    assert prompts.suggestions == ["Next"]
    assert SourceList(sources={"title": "Notes"}).sources == [{"title": "Notes"}]
    assert SourceList(sources=42).sources == []
    assert UsageSummary(usage="").usage == {}


def test_usage_snapshot_preserves_partial_counts_and_currency(monkeypatch) -> None:
    children: list[Any] = []
    monkeypatch.setattr(UsageSummary, "add_component", lambda self, item: children.append(item))
    usage = UsageSummary(
        usage={
            "input_tokens": 0,
            "settled": False,
            "provider_counts_complete": False,
            "cost": 0.5,
            "currency": "USD",
        }
    )
    labels = [item.text for item in children]
    assert "Input tokens: 0" in labels and "Cost (USD): 0.5" in labels
    assert "Usage may still change." in labels and "Provider counts are incomplete." in labels
    assert not any(label.startswith("Output tokens:") for label in labels)
    children.clear()
    usage.usage = {"output_tokens": 4, "settled": True, "provider_counts_complete": True}
    assert [item.text for item in children] == ["Usage", "Output tokens: 4"]
