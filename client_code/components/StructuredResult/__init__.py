# pyright: basic, reportMissingModuleSource=false
"""Display a run's structured result as the same tree the chat panel uses."""

from ...structured import render_structured
from ...styles import ensure_styles
from ._anvil_designer import StructuredResultTemplate


class StructuredResult(StructuredResultTemplate):
    def __init__(self, result=None, **properties):
        self._ready = False
        self._result = result
        self.init_components(result=result, **properties)
        ensure_styles(self)
        self._ready = True
        self._render()

    @property
    def result(self):
        return self._result

    @result.setter
    def result(self, value):
        self._result = value
        if self._ready:
            self._render()

    def _render(self):
        if self._result is None:
            self.html = '<p class="maivn-result-empty">No structured result yet.</p>'
            return
        self.html = render_structured(self._result, "Structured Output")
