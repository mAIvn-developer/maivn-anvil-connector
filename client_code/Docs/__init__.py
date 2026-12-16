# pyright: basic, reportMissingModuleSource=false
"""In-app Anvil + mAIvn integration guide.

Covers the Anvil-specific wiring only. The SDK reference (agents, tools,
swarms, structured output) lives at developer.maivn.io/docs and is linked, not
duplicated here. Skulpt-safe (no annotations/typing).
"""

from ..guide import render_guide
from ..shell import PageContent, PageShell
from ._anvil_designer import DocsTemplate

# The closing actions live inside the article so they line up with the text
# they follow, not with the sidebar beside it.
_NEXT = (
    '<section class="maivn-guide-next" aria-labelledby="guide-next-title">'
    '<h2 id="guide-next-title">Keep building</h2>'
    "<p>Ask a question about your own app, or go deeper in the SDK reference.</p>"
    '<div class="maivn-home-actions">'
    "<button class=\"maivn-action-primary\" onclick=\"anvil.call(this, 'nav', 'AskDocs')\">"
    "Ask mAIvn</button>"
    '<a href="https://developer.maivn.io/docs" target="_blank" rel="noopener noreferrer">'
    "Full SDK reference</a>"
    "<button class=\"maivn-action-link\" onclick=\"anvil.call(this, 'nav', 'Home')\">"
    "Back to home</button></div></section>"
)
_GUIDE = render_guide().replace("</article></div>", _NEXT + "</article></div>")


class Docs(DocsTemplate, PageShell):
    def __init__(self, anchor=None, **properties):
        self.init_components(**properties)
        self.scroll_on_show(anchor)
        self.add_component(PageContent(html=_GUIDE))
        self.mount_assistant(
            "Integration guide",
            (
                "Explain the section I am reading.",
                "Show me a minimal working example for this.",
                "What usually goes wrong here?",
            ),
            context=_section_in_view,
        )
        _follow_sections()


def _current_section():
    from anvil.js import window

    current = None
    article = window.document.querySelector(".maivn-scroll")
    toggle = window.document.querySelector(".maivn-guide-toggle")
    top = article.getBoundingClientRect().top if article is not None else 0
    if toggle is not None:
        top += toggle.getBoundingClientRect().height
    for section in window.document.querySelectorAll(".maivn-doc section"):
        if section.getBoundingClientRect().top > top + 80:
            break
        current = section
    return current


def _section_in_view():
    """The guide section at the top of the page, as "Integration guide › <title>"."""
    current = _current_section()
    heading = current.querySelector("h2") if current is not None else None
    title = heading.textContent.strip() if heading is not None else ""
    return "Integration guide › " + title if title else "Integration guide"


_following = {"on": False}


def _follow_sections():
    """Mark the sidebar link for the section being read, and keep it in view."""
    if _following["on"]:
        _mark_current()
        return
    _following["on"] = True
    try:
        from anvil.js import window

        # The page scrolls inside its own column, so listen in the capture phase.
        window.addEventListener(
            "scroll", lambda *args: _mark_current(), {"passive": True, "capture": True}
        )
    except Exception:
        pass  # Outside a browser (tests) there is nothing to follow.
    _mark_current()


def _mark_current():
    from anvil.js import window

    nav = window.document.querySelector(".maivn-guide-nav")
    if nav is None:
        return  # Another page is open.
    current = _current_section()
    target = "#" + current.id if current is not None else ""
    for link in nav.querySelectorAll("a"):
        if link.getAttribute("href") != target:
            link.removeAttribute("aria-current")
            continue
        if link.getAttribute("aria-current") == "location":
            continue
        link.setAttribute("aria-current", "location")
        group = link.closest("details")
        if group is not None:
            group.open = True
        sidebar = nav
        if sidebar is not None:
            box, row = sidebar.getBoundingClientRect(), link.getBoundingClientRect()
            # Scroll the topic list only, never the page.
            if row.top < box.top + 48 or row.bottom > box.bottom - 16:
                sidebar.scrollTop += row.top - box.top - box.height / 3
