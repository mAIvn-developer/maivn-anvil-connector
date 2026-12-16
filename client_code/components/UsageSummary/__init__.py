# pyright: basic, reportMissingModuleSource=false
"""Present token counts and cost supplied by the host application."""

from anvil import Label

from ...styles import ensure_styles
from ._anvil_designer import UsageSummaryTemplate


class UsageSummary(UsageSummaryTemplate):
    def __init__(self, usage=None, **properties):
        self._ready = False
        self.usage = usage
        self.init_components(usage=usage, **properties)
        ensure_styles(self)
        self._ready = True
        self._render()

    @property
    def usage(self):
        return dict(self._usage)

    @usage.setter
    def usage(self, value):
        self._usage = dict(value) if isinstance(value, dict) else {}
        if self._ready:
            self._render()

    def _render(self):
        self.clear()
        self.add_component(Label(text="Usage", role="maivn-usage-heading"))
        if self._usage.get("provider_counts_complete") is False:
            self.add_component(
                Label(text="Provider counts are incomplete.", role="maivn-usage-note")
            )
        if self._usage.get("settled") is False:
            self.add_component(Label(text="Usage may still change.", role="maivn-usage-note"))
        shown = False
        for key, label in (
            ("input_tokens", "Input tokens"),
            ("output_tokens", "Output tokens"),
            ("cache_read_input_tokens", "Cache read tokens"),
            ("cache_creation_input_tokens", "Cache creation tokens"),
            ("total_tokens", "Total tokens"),
            ("cost", "Cost"),
        ):
            value = self._usage.get(key)
            if isinstance(value, (int, float)) and not isinstance(value, bool):  # noqa: UP038
                if key == "cost" and self._usage.get("currency"):
                    label += " (" + str(self._usage["currency"]) + ")"
                self.add_component(Label(text=label + ": " + str(value), role="maivn-usage-item"))
                shown = True
        if not shown:
            self.add_component(Label(text="No usage available.", role="maivn-usage-empty"))
