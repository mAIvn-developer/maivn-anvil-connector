# pyright: basic, reportMissingModuleSource=false
"""Route guide citations or open the showcase."""

import anvil
from anvil import open_form

from ..guide import _SECTIONS
from ..shell import PAGE_ROUTES, start_showcase
from ._anvil_designer import StartupTemplate


class Startup(StartupTemplate):
    def __init__(self, **properties):
        self.init_components(**properties)
        start_showcase()
        get_hash = getattr(anvil, "get_url_hash", None)
        value = get_hash() if get_hash else ""
        if isinstance(value, str):
            for target, route in PAGE_ROUTES.items():
                if value == route:
                    open_form(target)
                    return
            if value in ("home-examples", "home-demo"):
                open_form("Home", anchor=value)
                return
            if value in (
                "c-panel",
                "c-run",
                "c-composer",
                "c-messages",
                "c-feed",
                "c-prompt",
                "c-badge",
                "c-pieces",
            ):
                open_form("ComponentGallery", anchor=value)
                return
            anchor = value[6:] if value.startswith("guide/") else value
            if anchor in [section[0] for section in _SECTIONS]:
                open_form("Docs", anchor=anchor)
                return
        open_form("Home")
