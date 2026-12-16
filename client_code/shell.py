# pyright: basic
"""Shared behaviour for forms rendered inside the standard-page shell.

Skulpt-safe (no annotations/typing). The shell's header buttons call
``anvil.call(this, 'nav', '<FormName>')``, which Anvil routes to the enclosing
form, so every top-level form mixes this in. Targets are validated against an
allowlist because the call originates from the DOM. Every page also carries
the Ask mAIvn drawer; ``mount_assistant`` tells it which page it is on.
"""

from anvil import HtmlTemplate, open_form
from anvil.js import window

PAGE_ROUTES = {
    "Home": "",
    "Docs": "guide",
    "ComponentGallery": "gallery",
    "Example_BasicChat": "examples/chat",
    "Example_InterruptApproval": "examples/approval",
    "Example_SwarmResearch": "examples/swarm",
}
_showcase = False


def start_showcase():
    # Only the showcase owns its tab. Embedded examples leave the host URL alone.
    global _showcase
    _showcase = True


def _scroll_to_top():
    # The page scrolls inside .maivn-scroll, below the header and beside the drawer.
    window.scrollTo({"top": 0, "left": 0, "behavior": "instant"})
    page = window.document.querySelector(".maivn-scroll")
    if page:
        page.scrollTop = 0


class PageShell:
    """Mixin for forms whose container is ``@theme:standard-page.html``."""

    def scroll_on_show(self, anchor):
        if anchor:
            self._anchor = anchor
            self.set_event_handler("show", self._scroll_to_anchor)

    def _scroll_to_anchor(self, **event_args):
        target = window.document.getElementById(self._anchor)
        if target is not None:
            target.focus({"preventScroll": True})
            target.scrollIntoView()

    def nav(self, target="Home", anchor=None, **event_args):
        if target == "AskDocs":
            self.ask()
        elif target in PAGE_ROUTES:
            if _showcase and getattr(window, "history", None) is not None:
                fragment = anchor if isinstance(anchor, str) else PAGE_ROUTES[target]
                window.history.replaceState(None, "", "#" + fragment)
            if target in ("Home", "Docs") and isinstance(anchor, str):
                open_form(target, anchor=anchor)
            else:
                open_form(target)
                _scroll_to_top()

    def mount_assistant(self, title, starters=None, context=None):
        from anvil.js import get_dom_node

        from .assistant import mount

        shell = get_dom_node(self).querySelector(".maivn-shell")
        if _showcase:
            window.document.title = title + " · mAIvn for Anvil"
        page = self.__class__.__name__
        if page.startswith("Example_"):
            page = "Home"
        if shell is not None and page in PAGE_ROUTES:
            link = shell.querySelector('[data-page="' + page + '"]')
            if link is not None:
                link.setAttribute("aria-current", "page")
        return mount(self, title, starters, context)

    def ask(self, question=None, **event_args):
        from .assistant import drawer

        drawer().open(question if isinstance(question, str) else None)

    def toggle_assistant(self, **event_args):
        from .assistant import drawer

        drawer().toggle()


class PageContent(HtmlTemplate, PageShell):
    """Slotted page content whose HTML controls use the same navigation allowlist."""
