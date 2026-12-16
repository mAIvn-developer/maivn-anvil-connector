from __future__ import annotations

import importlib
from pathlib import Path


def test_all_server_modules_import_in_anvil_load_order() -> None:
    """Every server module must import with the minimum supported Python version.

    Anvil auto-imports dependency server modules at startup (alphabetically) and
    forbids ``from __future__ import annotations`` in server modules, so any
    runtime-evaluated annotation mistake surfaces here.
    """
    server_dir = Path(__file__).resolve().parents[2] / "server_code"
    module_names = sorted(
        path.stem for path in server_dir.glob("*.py") if path.name not in {"__init__.py"}
    )
    assert {"gateway", "runner", "messages"} <= set(module_names)

    for name in module_names:
        importlib.import_module(f"maivn_anvil_connector.{name}")
