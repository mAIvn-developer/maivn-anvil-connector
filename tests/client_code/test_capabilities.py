from __future__ import annotations

import importlib
import sys
from types import ModuleType


def test_capability_sections_and_six_executable_recipes() -> None:
    capabilities = importlib.import_module("maivn_anvil_connector.capabilities")
    assert len(capabilities.EXAMPLES) == 6
    assert len({key for key, _, _, _ in capabilities.SECTIONS}) == len(capabilities.SECTIONS)
    for key, source in capabilities.EXAMPLES.items():
        compile(source, key, "exec")
    html = capabilities.render_capabilities()
    for key, _, _, recipe in capabilities.SECTIONS:
        assert f'id="{key}"' in html
        if recipe is not None:
            assert capabilities.EXAMPLES[recipe]
    for family in (
        "Memory",
        "Resources",
        "Skills",
        "Artifacts",
        "Jobs",
        "Threads",
        "Triggers",
        "Connections",
        "Decisions",
        "Telemetry",
        "MCP",
        "Privacy",
    ):
        assert family in html
    assert "service API" in html
    assert "no public close method" in html


def test_recipes_register_without_reading_secrets_or_contacting_services(monkeypatch) -> None:
    import anvil
    import anvil.secrets
    from maivn_anvil_connector import gateway

    capabilities = importlib.import_module("maivn_anvil_connector.capabilities")
    users = ModuleType("anvil.users")
    monkeypatch.setattr(users, "get_user", lambda: None, raising=False)
    monkeypatch.setitem(sys.modules, "anvil.users", users)
    monkeypatch.setattr(anvil, "users", users, raising=False)

    def forbidden(*args, **kwargs):
        raise AssertionError("Recipe import must not start SDK work or read app secrets")

    monkeypatch.setattr(gateway, "get_client", forbidden)
    monkeypatch.setattr(anvil.secrets, "get_secret", forbidden)
    registered = []
    monkeypatch.setattr(
        gateway, "register_action", lambda *args, **kwargs: registered.append((args, kwargs))
    )
    for key, source in capabilities.EXAMPLES.items():
        # A "<...>" name tells coverage this code has no source file to report on.
        exec(compile(source, f"<{key}>", "exec"), {})
    assert len(registered) >= 6
    for args, kwargs in registered:
        assert callable(args[1])
        assert callable(kwargs["authorize"])
        assert kwargs["authorize"]() is False


def test_recipe_html_escapes_source(monkeypatch) -> None:
    capabilities = importlib.import_module("maivn_anvil_connector.capabilities")
    monkeypatch.setitem(capabilities.EXAMPLES, "capability_knowledge", '<script>"&</script>')
    html = capabilities.render_recipe("capability_knowledge")
    assert "<script>" not in html
    assert "&lt;script&gt;&quot;&amp;&lt;/script&gt;" in html


def test_knowledge_recipe_derives_customer_and_returns_selected_fields(monkeypatch) -> None:
    from types import SimpleNamespace

    import anvil
    from maivn_anvil_connector import gateway

    capabilities = importlib.import_module("maivn_anvil_connector.capabilities")
    user = SimpleNamespace(get_id=lambda: "customer-1")
    users = ModuleType("anvil.users")
    monkeypatch.setattr(users, "get_user", lambda: user, raising=False)
    monkeypatch.setitem(sys.modules, "anvil.users", users)
    monkeypatch.setattr(anvil, "users", users, raising=False)
    subjects = []
    item = SimpleNamespace(
        resource_id="resource-1",
        memory_id="memory-1",
        name="Renewal",
        insight_type="preference",
        content="SECRET",
    )
    collection = SimpleNamespace(list=lambda **kwargs: [item])

    def for_user(subject):
        subjects.append(subject)
        return SimpleNamespace(list=collection.list, skills=collection, insights=collection)

    facade = SimpleNamespace(for_user=for_user)
    client = SimpleNamespace(memory=facade, resources=facade, skills=facade)
    monkeypatch.setattr(gateway, "get_client", lambda: client)
    monkeypatch.setattr(gateway, "register_action", lambda *args, **kwargs: None)
    namespace = {}
    exec(capabilities.EXAMPLES["capability_knowledge"], namespace)
    result = namespace["search_knowledge"]("renewal")
    assert subjects == ["customer-1"] * 3
    assert result["resources"] == [{"id": "resource-1", "name": "Renewal"}]
    assert "SECRET" not in repr(result)


def test_job_recipe_bounds_validate_against_the_installed_sdk() -> None:
    import ast

    from maivn import HostedJobOptions
    from maivn_contracts.scenarios import ScenarioAgentBinding

    capabilities = importlib.import_module("maivn_anvil_connector.capabilities")
    tree = ast.parse(capabilities.EXAMPLES["capability_jobs"])
    constructor = next(
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "HostedJobOptions"
    )
    job = eval(
        compile(ast.Expression(constructor), "<job_options>", "eval"),
        {
            "HostedJobOptions": HostedJobOptions,
            "ScenarioAgentBinding": ScenarioAgentBinding,
            "request_key": "logical-request-1",
            "agent_id": "agent-1",
        },
    )
    assert job.max_steps == 4
    assert job.max_duration_seconds == 30.0
    assert job.registered_agent.agent_id == "agent-1"
