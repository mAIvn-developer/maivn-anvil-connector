# pyright: basic, reportMissingModuleSource=false
"""Official v2 partner badge, self-contained for dependency hosts."""

from ._anvil_designer import PoweredByBadgeTemplate
from .assets import DARK, LIGHT


class PoweredByBadge(PoweredByBadgeTemplate):
    def __init__(self, theme="light", **properties):
        self._theme = "light"
        self._ready = False
        self.init_components(theme=theme, **properties)
        self._ready = True
        self._render()

    @property
    def theme(self):
        return self._theme

    @theme.setter
    def theme(self, value):
        if value not in ("light", "dark"):
            raise ValueError("Badge theme must be light or dark")
        self._theme = value
        if self._ready:
            self._render()

    def _render(self):
        svg = DARK if self._theme == "dark" else LIGHT
        # The link supplies the accessible name. Avoid duplicate title IDs
        # when several instances of the official artwork share a page.
        svg = svg.replace('role="img" aria-labelledby="title"', 'aria-hidden="true"')
        svg = svg.replace('id="title"', "")
        svg = svg.replace("<svg ", '<svg style="display:block;width:176px;height:auto;" ')
        self.html = (
            '<a class="maivn-powered" href="https://maivn.io" target="_blank" '
            'rel="noopener noreferrer" aria-label="Powered by mAIvn" '
            'style="display:inline-flex;vertical-align:middle;padding:6px 0;max-width:100%;">'
            + svg
            + "</a>"
        )
