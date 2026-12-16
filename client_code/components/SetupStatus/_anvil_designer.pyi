"""The designer supplies this template at runtime."""

from typing import Any

from anvil import ColumnPanel

class SetupStatusTemplate(ColumnPanel):
    def init_components(self, **properties: Any) -> None: ...
