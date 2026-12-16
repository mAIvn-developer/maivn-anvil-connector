from __future__ import annotations

import importlib
from types import SimpleNamespace
from typing import Any, cast

import anvil
import anvil.secrets
import pytest
from maivn_anvil_connector import registry


def test_dependency_import_does_not_register_or_read_secret(monkeypatch) -> None:
    from maivn_anvil_connector import demo_agents

    registry.reset()
    monkeypatch.setattr(anvil, "app", SimpleNamespace(id="consumer-app"), raising=False)
    monkeypatch.setattr(
        anvil.secrets, "get_secret", lambda _: pytest.fail("unexpected secret read")
    )
    importlib.reload(demo_agents)
    with pytest.raises(registry.UnknownAgentError):
        registry.resolve_agent("basic_chat")


def test_showcase_auto_registers_and_explicit_registration_works(monkeypatch) -> None:
    from maivn_anvil_connector import config, demo_agents

    anvil.secrets._set("MAIVN_API_KEY", "sk-test")
    registry.reset()
    monkeypatch.setattr(anvil, "app", SimpleNamespace(id="5FNYHSXKRXM44N4P"), raising=False)
    importlib.reload(demo_agents)
    assert registry.resolve_agent("ask_maivn_docs") is not None
    for key in ("basic_chat", "interrupt_approval", "swarm_research"):
        with pytest.raises(registry.UnknownAgentError):
            registry.resolve_agent(key)
    # A private fixture can opt into the full set.
    demo_agents.register_demo_agents()
    for key in ("basic_chat", "interrupt_approval", "swarm_research", "ask_maivn_docs"):
        assert registry.resolve_agent(key) is not None
    approval = registry.resolve_agent("interrupt_approval")
    assert registry.interrupt_mode("interrupt_approval") == "local"
    assert registry.interrupt_client("interrupt_approval") is approval.client
    registry.reset()
    monkeypatch.setattr(anvil, "app", SimpleNamespace(id="consumer-app"), raising=False)
    config.configure(api_key="host-key")
    demo_agents.register_demo_agents()
    assert registry.resolve_agent("basic_chat") is not None


def test_approval_preview_requires_human_input_and_never_deletes() -> None:
    from maivn_anvil_connector import demo_agents

    agent = demo_agents._build_interrupt_approval("sk-test")
    assert agent.force_final_tool
    assert any(tool.final_tool for tool in agent.compile_tools())
    tools = {tool.name: tool for tool in cast(list[Any], agent.tools)}
    tool = tools["preview_record_change"]
    dependencies = tool.target.__maivn_interrupt_dependencies__
    assert dependencies[0].arg_name == "approved"
    assert dependencies[0].input_type == "boolean"
    assert "not applied" in str(tool.target(False)).lower()
    assert "preview" in str(tool.target(True)).lower()


def test_missing_key_and_failed_builder_never_log_secrets(monkeypatch, capsys) -> None:
    from maivn_anvil_connector import demo_agents

    registry.reset()
    demo_agents.register_demo_agents()
    anvil.secrets._set("MAIVN_API_KEY", "sk-test")
    monkeypatch.setattr(
        demo_agents, "_BUILDERS", {"broken": lambda _: (_ for _ in ()).throw(ValueError("sk-test"))}
    )
    demo_agents.register_demo_agents()
    assert "sk-test" not in capsys.readouterr().out
