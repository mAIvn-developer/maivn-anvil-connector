# pyright: basic, reportMissingModuleSource=false
"""Compact, readable status for a run."""

from anvil import Label
from anvil.js import get_dom_node

from ...styles import ensure_styles
from ._anvil_designer import RunStatusTemplate


class RunStatus(RunStatusTemplate):
    def __init__(self, status="idle", detail="", **properties):
        self._ready = False
        self._status = status or "idle"
        self._detail = detail or ""
        self.init_components(status=status, detail=detail, **properties)
        ensure_styles(self)
        node = get_dom_node(self)
        node.setAttribute("role", "status")
        node.setAttribute("aria-atomic", "true")
        self._ready = True
        self._render()

    @property
    def status(self):
        return self._status

    @status.setter
    def status(self, value):
        self._status = value or "idle"
        if self._ready:
            self._render()

    @property
    def detail(self):
        return self._detail

    @detail.setter
    def detail(self, value):
        self._detail = value or ""
        if self._ready:
            self._render()

    def _render(self):
        self.clear()
        self.add_component(
            Label(
                text="Status: " + str(self._status).replace("_", " ").capitalize(),
                role="maivn-run-status",
            )
        )
        if self._detail:
            self.add_component(Label(text=str(self._detail), role="maivn-run-detail"))
