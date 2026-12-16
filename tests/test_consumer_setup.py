from __future__ import annotations

import re
import socket
import sys
from pathlib import Path
from types import SimpleNamespace

import anvil.secrets
import pytest
from maivn_anvil_connector import guide, registry


@pytest.mark.parametrize("source", ["README", "Guide"])
def test_first_agent_examples_register_and_render_offline(monkeypatch, source):
    """Run the published snippets with real SDK constructors and an offline Anvil form."""

    def offline(*args, **kwargs):
        raise AssertionError("Example setup tried to contact a service")

    monkeypatch.setattr(socket.socket, "connect", offline)
    for field in ("_agents", "_callbacks", "_ceilings"):
        monkeypatch.setattr(registry, field, {})
    anvil.secrets._set("MAIVN_API_KEY", "offline-example")
    users = SimpleNamespace()
    users.get_user = lambda: users.current
    monkeypatch.setitem(sys.modules, "anvil.users", users)
    monkeypatch.setattr(anvil, "users", users, raising=False)
    if source == "README":
        readme = Path(__file__).resolve().parents[1] / "README.md"
        server, panel = re.findall(
            r"```python\n(.*?)\n```", readme.read_text(encoding="utf-8"), re.S
        )
        keys = ["support"]
    else:
        server = guide.EXAMPLES["configure"] + guide.EXAMPLES["register"]
        panel = guide.EXAMPLES["panel"]
        keys = ["support", "researcher", "writer", "research"]

    namespace = {}
    exec(server, namespace)
    assert registry.resolve_agent("support") is namespace["support"]
    for key in keys:
        assert registry.run_ceiling(key) == "0.50"
        for denied_user in (None, {"can_use_agents": False}):
            users.current = denied_user
            with pytest.raises(PermissionError):
                registry.authorize_agent(key)
        users.current = {"can_use_agents": True}
        registry.authorize_agent(key)

    components = []
    form = SimpleNamespace(add_component=components.append)
    exec(panel, {"self": form})
    assert components == [form.chat]
    assert form.chat.agent_key == "support"
