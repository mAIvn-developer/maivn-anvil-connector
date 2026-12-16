from __future__ import annotations

import sys
from datetime import datetime
from types import SimpleNamespace
from typing import Any, cast

import pytest


def test_gateway_factories_and_registered_actions(monkeypatch):
    from maivn_anvil_connector import config, gateway, registry

    monkeypatch.setitem(
        sys.modules,
        "maivn",
        SimpleNamespace(Client=lambda **kw: kw, Agent=lambda **kw: kw, Swarm=lambda **kw: kw),
    )
    config.configure(api_key="secret")
    assert gateway.get_client(timeout=3) == {"api_key": "secret", "timeout": 3}
    assert cast(Any, gateway.create_agent("helper", description="x"))["name"] == "helper"
    assert registry.resolve_agent("helper")["api_key"] == "secret"
    assert cast(Any, gateway.create_swarm("team", ["agent"]))["agents"] == ["agent"]
    gateway.register_action(
        "items.list", lambda **kw: {"when": datetime(2020, 1, 1)}, authorize=lambda **kw: True
    )
    assert gateway.call_action("items.list")["when"] == datetime(2020, 1, 1)


def test_gateway_denies_and_sanitizes_errors():
    from maivn_anvil_connector import gateway

    gateway.register_action("private", lambda: "secret", authorize=lambda: 1)
    with pytest.raises(Exception, match="Action unavailable"):
        gateway.call_action("private")
    gateway.register_action(
        "broken", lambda: (_ for _ in ()).throw(ValueError("secret")), authorize=lambda: True
    )
    with pytest.raises(Exception, match="Action failed") as error:
        gateway.call_action("broken")
    assert "secret" not in str(error.value)
    with pytest.raises(Exception, match="Action unavailable"):
        gateway.call_action("__class__.__dict__")
    with pytest.raises(ValueError):
        gateway.register_action("", lambda: None, authorize=lambda: True)


def test_gateway_serialization_and_status():
    from maivn_anvil_connector import gateway

    class Model:
        def model_dump(self, *, mode):
            assert mode == "json"
            return {"id": "a"}

    gateway.register_action("model", lambda: Model(), authorize=lambda: True)
    assert gateway.call_action("model") == {"id": "a"}
    gateway.register_action("stream", lambda: iter([1]), authorize=lambda: True)
    with pytest.raises(Exception, match="Action failed"):
        gateway.call_action("stream")
    status = gateway.connector_status()
    assert isinstance(status["sdk_available"], bool)
    assert status["key_configured"] is False
    assert isinstance(status["issues"], list)


@pytest.mark.parametrize(
    ("version", "supported"),
    [((3, 10), False), ((3, 11), True), ((3, 12), True)],
)
def test_status_checks_the_python_runtime(monkeypatch, version, supported):
    from maivn_anvil_connector import gateway

    monkeypatch.setattr(gateway, "sys", SimpleNamespace(version_info=version))
    status = gateway.connector_status()
    assert status["python_supported"] is supported
    issue = "Python 3.11 or newer is required by the SDK."
    assert (issue in status["issues"]) is not supported


def test_status_identifies_missing_host_tables(monkeypatch):
    from maivn_anvil_connector import gateway

    monkeypatch.setattr(gateway, "app_tables", SimpleNamespace())
    status = gateway.connector_status()
    assert status["tables_ready"] is False
    assert any("maivn_events, maivn_io" in issue for issue in status["issues"])


@pytest.mark.parametrize(
    ("sdk_version", "supported"),
    [("2.5.0", False), ("3.2.0", False), ("3.3.0", True), ("3.4.0", True), ("4.0.0", False)],
)
def test_status_checks_the_supported_sdk_range(monkeypatch, sdk_version, supported):
    from maivn_anvil_connector import gateway

    monkeypatch.setattr(gateway.importlib.metadata, "version", lambda _: sdk_version)
    status = gateway.connector_status()
    assert status["sdk_supported"] is supported
    install_issue = "Install maivn>=3.3.0,<4 in the server environment."
    assert (install_issue in status["issues"]) is not supported
