# pyright: basic, reportMissingModuleSource=false
"""Display a safe, local view of connector setup readiness."""

from anvil import Label

from ...styles import ensure_styles
from ...ui import button
from ._anvil_designer import SetupStatusTemplate

_CHECKS = (
    ("python_supported", "Python", "Use Python 3.11 or newer."),
    ("sdk_available", "mAIvn SDK", "Install the mAIvn SDK in the server environment."),
    ("sdk_supported", "SDK version", "Install a supported mAIvn SDK version."),
    ("key_configured", "API key", "Set MAIVN_API_KEY and call config.configure()."),
    ("tables_ready", "Data Tables", "Create the maivn_events and maivn_io Data Tables."),
)


class SetupStatus(SetupStatusTemplate):
    def __init__(self, status=None, **properties):
        self._ready = False
        self._status = dict(status) if isinstance(status, dict) else {}
        self.init_components(status=status, **properties)
        ensure_styles(self)
        self._ready = True
        self._render()

    @property
    def status(self):
        return dict(self._status)

    @status.setter
    def status(self, value):
        self._status = dict(value) if isinstance(value, dict) else {}
        if self._ready:
            self._render()

    def _refresh(self, **event_args):
        self.raise_event("x-refresh")
        self.raise_event("refresh")

    def _render(self):
        self.clear()
        self.add_component(Label(text="Setup status", role="maivn-setup-heading"))
        for key, title, remedy in _CHECKS:
            value = self._status.get(key)
            state = "Ready" if value is True else "Needs attention" if value is False else "Unknown"
            self.add_component(Label(text=title + ": " + state, role="maivn-setup-check"))
            if value is False:
                self.add_component(Label(text=remedy, role="maivn-setup-issue"))
        self.add_component(button("Refresh status", self._refresh, role="maivn-btn-secondary"))
