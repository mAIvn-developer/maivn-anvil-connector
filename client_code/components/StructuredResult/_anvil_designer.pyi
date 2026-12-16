"""The designer supplies this template at runtime."""

from typing import Any

from anvil import HtmlTemplate

class StructuredResultTemplate(HtmlTemplate):
    def init_components(self, **properties: Any) -> None: ...
