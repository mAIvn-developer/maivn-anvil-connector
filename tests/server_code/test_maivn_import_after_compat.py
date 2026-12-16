from __future__ import annotations

import importlib


def test_sdk_imports_with_the_native_runtime() -> None:
    """Import the installed SDK without patching Python’s standard library."""
    importlib.import_module("maivn_anvil_connector")
    importlib.import_module("maivn.messages")
