from __future__ import annotations

from types import SimpleNamespace

import anvil
import anvil.secrets
import pytest
from maivn_anvil_connector import config


def test_resolve_api_key_from_secret(monkeypatch) -> None:
    monkeypatch.setattr(anvil, "app", SimpleNamespace(id="5FNYHSXKRXM44N4P"), raising=False)
    anvil.secrets._set("MAIVN_API_KEY", "sk-live")
    assert config.resolve_api_key() == "sk-live"


def test_resolve_api_key_explicit_override() -> None:
    assert config.resolve_api_key("sk-override") == "sk-override"


def test_missing_secret_raises_clear_error() -> None:
    with pytest.raises(config.MaivnConfigError):
        config.resolve_api_key()


@pytest.mark.parametrize("value", ["", "  ", 123, False])
def test_invalid_explicit_key_rejected(value) -> None:
    with pytest.raises(config.MaivnConfigError):
        config.resolve_api_key(value)


def test_blank_secret_rejected(monkeypatch) -> None:
    monkeypatch.setattr(anvil, "app", SimpleNamespace(id="5FNYHSXKRXM44N4P"), raising=False)
    anvil.secrets._set("MAIVN_API_KEY", "  ")
    with pytest.raises(config.MaivnConfigError):
        config.resolve_api_key()


def test_consumer_never_reads_dependency_secret(monkeypatch) -> None:
    monkeypatch.setattr(anvil, "app", SimpleNamespace(id="consumer"), raising=False)
    monkeypatch.setattr(anvil.secrets, "get_secret", lambda _: pytest.fail("dependency key read"))
    with pytest.raises(config.MaivnConfigError, match="config.configure"):
        config.resolve_api_key()
    config.configure(api_key="host-key")
    assert config.resolve_api_key() == "host-key"
    assert config.resolve_api_key("explicit-key") == "explicit-key"


def test_local_showcase_reads_its_operators_environment_only_when_marked(monkeypatch) -> None:
    monkeypatch.setattr(anvil, "app", SimpleNamespace(id="local-copy"), raising=False)
    monkeypatch.setattr(anvil.secrets, "get_secret", lambda _: (_ for _ in ()).throw(KeyError()))
    monkeypatch.setenv("MAIVN_API_KEY", "env-key")
    monkeypatch.delenv("MAIVN_ANVIL_LOCAL_SHOWCASE", raising=False)
    # A key in the environment alone never makes a consuming app a showcase.
    assert not config.is_showcase()
    with pytest.raises(config.MaivnConfigError, match="config.configure"):
        config.resolve_api_key()
    monkeypatch.setenv("MAIVN_ANVIL_LOCAL_SHOWCASE", "1")
    assert config.is_showcase()
    assert config.resolve_api_key() == "env-key"
    monkeypatch.delenv("MAIVN_API_KEY")
    with pytest.raises(config.MaivnConfigError, match="App Secret"):
        config.resolve_api_key()
