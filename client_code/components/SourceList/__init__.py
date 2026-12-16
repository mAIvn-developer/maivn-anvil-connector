# pyright: basic, reportMissingModuleSource=false
"""Display sources and let the host decide how to open one."""

from anvil import Label

from ...styles import ensure_styles
from ...ui import button
from ._anvil_designer import SourceListTemplate


class SourceList(SourceListTemplate):
    def __init__(self, sources=None, **properties):
        self._ready = False
        self.sources = sources
        self.init_components(sources=sources, **properties)
        ensure_styles(self)
        self._ready = True
        self._render()

    @property
    def sources(self):
        return list(self._sources)

    @sources.setter
    def sources(self, value):
        if isinstance(value, dict):
            value = [value]
        if not isinstance(value, (list, tuple)):
            value = []
        self._sources = [dict(source) for source in value if isinstance(source, dict)]
        if self._ready:
            self._render()

    def _select(self, source):
        def handler(**event_args):
            snapshot = dict(source)
            self.raise_event("x-source", source=dict(snapshot))
            self.raise_event("source", source=snapshot)

        return handler

    def _render(self):
        self.clear()
        self.add_component(Label(text="Sources", role="maivn-sources-heading"))
        if not self._sources:
            self.add_component(Label(text="No sources yet.", role="maivn-sources-empty"))
        for source in self._sources:
            title = str(source.get("title") or "Untitled source")
            self.add_component(
                button(title, self._select(source), role="maivn-source", align="left")
            )
            for key in ("description", "url"):
                if source.get(key):
                    self.add_component(Label(text=str(source[key]), role="maivn-source-" + key))
