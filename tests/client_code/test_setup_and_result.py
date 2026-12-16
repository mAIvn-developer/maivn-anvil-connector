from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import yaml
from maivn_anvil_connector.components.SetupStatus import SetupStatus
from maivn_anvil_connector.components.StructuredResult import StructuredResult

ROOT = Path(__file__).resolve().parents[2] / "client_code" / "components"


def test_designer_contracts() -> None:
    for cls, prop, events in [
        (SetupStatus, "status", {"refresh"}),
        (StructuredResult, "result", set()),
    ]:
        metadata = yaml.safe_load((ROOT / cls.__name__ / "form_template.yaml").read_text())
        assert {p["name"] for p in metadata["properties"]} == {prop}
        assert {event["name"] for event in metadata.get("events", [])} == events


def test_setup_status_uses_only_known_fields_and_requests_refresh(monkeypatch: Any) -> None:
    children: list[Any] = []
    monkeypatch.setattr(SetupStatus, "add_component", lambda self, child: children.append(child))
    monkeypatch.setattr(SetupStatus, "clear", lambda self: children.clear())
    status = SetupStatus(
        status={"key_configured": False, "secret": "secret-value", "issues": ["secret-value"]}
    )
    labels = [child.text for child in children]
    assert "API key: Needs attention" in labels
    assert "Set MAIVN_API_KEY and call config.configure()." in labels
    assert all("secret-value" not in text for text in labels)
    assert "Python: Unknown" in labels
    status.status = {"key_configured": True}
    assert "API key: Ready" in [child.text for child in children]
    events: list[str] = []
    status.raise_event = lambda event_name, **event_args: events.append(event_name)
    status._refresh()
    assert events == ["x-refresh", "refresh"]


@pytest.mark.parametrize(
    ("value", "expected"), [(0, "0"), (False, "false"), ([], "[]"), ({}, "{}")]
)
def test_structured_result_preserves_falsey_values(value: Any, expected: str) -> None:
    component = StructuredResult(result=value)
    assert expected in component.html
    assert "No structured result" not in component.html
    component.result = None
    assert "No structured result yet" in component.html


def test_structured_result_escapes_html() -> None:
    component = StructuredResult(result={"value": "<script>alert(1)</script>"})
    assert "<script>" not in component.html
    assert "&lt;script&gt;" in component.html
