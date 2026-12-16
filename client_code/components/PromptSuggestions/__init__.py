# pyright: basic, reportMissingModuleSource=false
"""Native buttons for reusable prompt suggestions."""

from anvil import Label

from ...styles import ensure_styles
from ...ui import button
from ._anvil_designer import PromptSuggestionsTemplate


class PromptSuggestions(PromptSuggestionsTemplate):
    def __init__(self, suggestions=None, **properties):
        self._ready = False
        self.suggestions = suggestions
        self.init_components(suggestions=suggestions, **properties)
        ensure_styles(self)
        self._ready = True
        self._render()

    @property
    def suggestions(self):
        return list(self._suggestions)

    @suggestions.setter
    def suggestions(self, value):
        if isinstance(value, str):
            value = [value]
        if not isinstance(value, (list, tuple)):
            value = []
        self._suggestions = [text for text in value if isinstance(text, str) and text.strip()]
        if self._ready:
            self._render()

    def _select(self, text):
        def handler(**event_args):
            self.raise_event("x-suggestion", text=text)
            self.raise_event("suggestion", text=text)

        return handler

    def _render(self):
        self.clear()
        self.add_component(Label(text="Suggested prompts", role="maivn-suggestions-heading"))
        if not self._suggestions:
            self.add_component(Label(text="No suggestions yet.", role="maivn-suggestions-empty"))
        for text in self._suggestions:
            self.add_component(
                button(text, self._select(text), role="maivn-suggestion", align="left")
            )
