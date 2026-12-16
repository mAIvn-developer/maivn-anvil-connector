# pyright: basic, reportMissingModuleSource=false
"""Ask mAIvn as a page-aware drawer, the way the Developer Portal offers it.

Skulpt-safe (no annotations/typing). One drawer and one conversation exist for
the whole browser tab: each page moves the same drawer into its shell, so a
question asked on the guide is still there on the component page. The drawer
tells the assistant which page, and which guide section, is on screen.
"""

import json

from anvil import HtmlTemplate, Timer

from .client import MaivnClient
from .components.MaivnChatPanel import MaivnChatPanel
from .markdown import escape_html
from .run_controller import server_call

_STORE_KEY = "maivn-ask-thread"
_DEFAULT_STARTERS = (
    "How do I connect my first agent?",
    "How do I add human approval?",
    "How do I match the components to my brand?",
)

# Resizing runs in the browser so dragging stays smooth: the width is a CSS variable
# on the shell, kept between visits. Double-click or Home resets it.
_WIDTH_KEY = "maivn-ask-width"
_RESIZE = (
    "const s=this.closest('.maivn-shell'),d=s.querySelector('.maivn-ask-drawer');"
    "const max=()=&gt;Math.min(760,innerWidth*0.7);"
    "const put=v=&gt;{v=Math.round(Math.min(Math.max(v,320),max()));"
    "s.style.setProperty('--maivn-ask-width',v+'px');this.setAttribute('aria-valuenow',v);"
    "try{localStorage.setItem('" + _WIDTH_KEY + "',v)}catch(_){}};"
    "const reset=()=&gt;{s.style.removeProperty('--maivn-ask-width');"
    "this.setAttribute('aria-valuenow',Math.round(d.getBoundingClientRect().width));"
    "try{localStorage.removeItem('" + _WIDTH_KEY + "')}catch(_){}};"
)
_HANDLE = (
    '<div class="maivn-ask-resize" role="separator" aria-orientation="vertical" tabindex="0" '
    'aria-label="Resize Ask mAIvn" aria-valuemin="320" aria-valuemax="760" aria-valuenow="432" '
    'title="Drag to resize · double-click to reset" '
    'onpointerdown="' + _RESIZE + "if(event.button!==0)return;event.preventDefault();"
    "const x=event.clientX,w=d.getBoundingClientRect().width;"
    "this.setPointerCapture(event.pointerId);s.classList.add('maivn-ask-resizing');"
    "this.onpointermove=e=&gt;put(w+x-e.clientX);"
    "this.onpointerup=this.onpointercancel=()=&gt;{this.onpointermove=null;"
    "s.classList.remove('maivn-ask-resizing')};\" "
    'ondblclick="' + _RESIZE + 'reset()" '
    'onkeydown="' + _RESIZE + "const w=d.getBoundingClientRect().width;"
    "if(event.key==='ArrowLeft'){event.preventDefault();put(w+24)}"
    "else if(event.key==='ArrowRight'){event.preventDefault();put(w-24)}"
    "else if(event.key==='Home'){event.preventDefault();reset()}"
    "else if(event.key==='Escape'){event.preventDefault();anvil.call(this,'close')}\"></div>"
)

_LAYOUT = (
    _HANDLE
    + """
<div class="maivn-ask"
  onkeydown="if(event.key==='Escape'){event.preventDefault();anvil.call(this,'close')}">
  <header class="maivn-ask-header">
    <img class="maivn-ask-mark" src="_/theme/maivn-brain-v2-light.svg" alt=""
      width="20" height="20">
    <h2>Ask mAIvn</h2>
    <span class="maivn-live-status">Live</span>
    <button type="button" class="maivn-ask-new" title="Clear this tab’s chat history"
      onclick="anvil.call(this,'new_chat')"><svg viewBox="0 0 24 24" width="14" height="14"
      fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"
      aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>New chat</button>
    <button type="button" class="maivn-ask-icon" title="Close" aria-label="Close Ask mAIvn"
      onclick="anvil.call(this,'close')"><svg viewBox="0 0 24 24" width="16" height="16"
      fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"
      aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg></button>
  </header>
  <div class="maivn-ask-reading" anvil-slot="reading"></div>
  <div class="maivn-ask-chat" anvil-slot="chat"></div>
  <footer class="maivn-ask-privacy">
    <p>Keep API keys and private data out of this public chat.</p>
    <details>
      <summary>How chat data is kept</summary>
      <p>New chat clears the history in this tab. The server cleans up public runs after
        24 hours of inactivity as later runs finish.</p>
    </details>
  </footer>
</div>
"""
)

_READING = (
    '<span class="maivn-ask-reading-label">Reading</span>'
    '<span class="maivn-ask-reading-title" title="{title}">{title}</span>'
)

_STARTER = (
    '<button type="button" class="maivn-ask-starter" '
    "onclick=\"anvil.call(this,'ask_starter',{index})\">{text}</button>"
)


class _Fragment(HtmlTemplate):
    """Escaped HTML whose buttons call back into the drawer."""

    def __init__(self, drawer, html):
        super().__init__(html=html)
        self._drawer = drawer

    def ask_starter(self, index=0, **event_args):
        self._drawer.ask_starter(index)


class AskMaivnDrawer(HtmlTemplate):
    def __init__(self, panel_factory=None):
        super().__init__(html=_LAYOUT)
        self._panel_factory = panel_factory or _new_panel
        self._page = ""
        self._starters = list(_DEFAULT_STARTERS)
        self._context = None
        self._shell = None
        self._narrow = None
        self._checked_setup = False
        self._setup_timer = Timer(interval=0)
        self._setup_timer.set_event_handler("tick", self._check_setup)
        self.add_component(self._setup_timer, slot="reading")
        self._reading = _Fragment(self, "")
        self._shown_reading = None
        self._starter_list = _Fragment(self, "")
        try:
            from anvil.js import window

            # The page scrolls inside its own column, so listen in the capture phase.
            window.addEventListener("scroll", self._on_scroll, {"passive": True, "capture": True})
            self._narrow = window.matchMedia("(max-width: 780px)")
            self._narrow.addEventListener("change", self._sync)
        except Exception:
            pass  # Outside a browser (tests) there is nothing to follow.
        self.add_component(self._reading, slot="reading")
        self._panel = None
        self._replace_panel(_load_thread())

    # MARK: page awareness

    def set_page(self, title, starters=None, context=None):
        """Name the page on screen; ``context`` may return a more precise place on it."""
        self._page = title or ""
        self._context = context
        self._starters = list(starters or _DEFAULT_STARTERS)[:3]
        self._render_reading()
        self._render_starters()

    def reading(self):
        place = self._context() if self._context is not None else None
        return place or self._page

    def _render_reading(self):
        title = self.reading()
        if title == self._shown_reading:
            return
        self._shown_reading = title
        self._reading.visible = bool(title)
        self._reading.html = _READING.format(title=escape_html(title)) if title else ""

    def _on_scroll(self, *args):
        # The guide names the section in view; follow it while the drawer is open.
        if _state["open"] and self._context is not None:
            self._render_reading()

    # MARK: open and close

    def attach(self, shell_node):
        self._shell = shell_node
        # A width the person chose earlier comes back on every page.
        try:
            from anvil.js import window

            width = window.localStorage.getItem(_WIDTH_KEY)
            if shell_node is not None and width and str(width).isdigit():
                shell_node.style.setProperty("--maivn-ask-width", str(width) + "px")
        except Exception:
            pass  # Storage can be disabled; the default width still works.

    @property
    def is_open(self):
        return _state["open"]

    def open(self, question=None):
        _state["open"] = True
        self._sync()
        self._render_reading()
        if question:
            self._panel.send_message(question)
        elif not self._checked_setup:
            # Start Anvil while the visitor types. No agent, prompt or model call.
            self._setup_timer.interval = 0.1
        # Opening the narrow drawer first leaves the phone keyboard closed.
        self._focus(".maivn-ask-icon" if self._is_overlay() else ".maivn-ask-chat textarea")

    def _check_setup(self, **event_args):
        self._setup_timer.interval = 0
        if self._checked_setup or not self.is_open or self._panel.busy:
            return
        self._checked_setup = True
        try:
            setup = MaivnClient(call=server_call).status()
        except Exception:
            return  # A real send can still succeed after a transient setup failure.
        if setup.get("issues"):
            from anvil.js import get_dom_node

            badge = get_dom_node(self).querySelector(".maivn-live-status")
            if badge is not None:
                badge.textContent = "Offline"
                badge.title = "Live answers are unavailable in this preview."

    def close(self, **event_args):
        _state["open"] = False
        self._sync()
        if self._shell is not None:
            launcher = self._shell.querySelector(".maivn-ask-launcher")
            if launcher:
                launcher.focus()

    def toggle(self):
        if self.is_open:
            self.close()
        else:
            self.open()

    def _is_overlay(self):
        return self._narrow is not None and self._narrow.matches

    def _sync(self, *args):
        if self._shell is None:
            return
        opened = self.is_open
        self._shell.setAttribute("data-assistant", "open" if opened else "closed")
        launcher = self._shell.querySelector(".maivn-ask-launcher")
        if launcher is not None:
            launcher.setAttribute("aria-expanded", "true" if opened else "false")
        page = self._shell.querySelector(".maivn-page")
        if page is not None:
            if opened and self._is_overlay():
                page.setAttribute("inert", "")
            else:
                page.removeAttribute("inert")

    def _focus(self, selector=".maivn-ask-chat textarea"):
        from anvil.js import get_dom_node

        control = get_dom_node(self).querySelector(selector)
        if control:
            control.focus({"preventScroll": True})

    # MARK: conversation

    def ask_starter(self, index=0):
        if 0 <= int(index) < len(self._starters):
            self._panel.send_message(self._starters[int(index)])

    def new_chat(self, **event_args):
        if self._panel is not None and self._panel.busy:
            self._panel.cancel()
        _save_thread([])
        self._replace_panel([])
        self._focus()

    def _replace_panel(self, history):
        if self._panel is not None:
            self._panel.remove_from_parent()
            self._starter_list.remove_from_parent()
        self._panel = self._panel_factory()
        self._panel.set_context_provider(self.reading)
        self._panel.set_event_handler("event", self._on_event)
        self._panel.set_event_handler("x-started", self._on_started)
        if history:
            self._panel.load_history(history)
        self.add_component(self._starter_list, slot="chat")
        self.add_component(self._panel, slot="chat")
        self._render_starters()

    def _mark_empty(self, empty):
        # "New chat" only appears once there is a conversation to clear.
        from anvil.js import get_dom_node

        root = get_dom_node(self).querySelector(".maivn-ask")
        if root is not None:
            root.setAttribute("data-empty", "true" if empty else "false")

    def _render_starters(self):
        empty = not self._panel.history
        self._mark_empty(empty)
        self._starter_list.visible = empty
        self._starter_list.html = (
            '<div class="maivn-ask-welcome">'
            "<h3>What are you building?</h3>"
            "<p>Find setup steps and examples with links to the docs behind each answer.</p>"
            "</div>"
            '<div class="maivn-ask-starters" role="group" aria-label="Suggested questions">'
            '<span class="maivn-ask-prompt-label">Try a question</span>'
            + "".join(
                _STARTER.format(index=index, text=escape_html(text))
                for index, text in enumerate(self._starters)
            )
            + "</div>"
            if empty
            else ""
        )

    def _on_started(self, **event_args):
        # Your question is on screen now; the suggestions have done their job.
        self._checked_setup = True
        self._starter_list.visible = False
        self._mark_empty(False)

    def _on_event(self, event=None, **event_args):
        self._starter_list.visible = False
        if getattr(event, "kind", "") == "final":
            _save_thread(self._panel.history)
        self._render_reading()


def _new_panel():
    return MaivnChatPanel(
        agent_key="ask_maivn_docs",
        demo=False,
        show_badge=False,
        allow_attachments=False,
        empty_title="Ask about mAIvn in Anvil",
        empty_message="Answers come from the documentation and the page you are reading.",
    )


# MARK: one drawer per browser tab

_state = {"open": False, "drawer": None}


def drawer():
    if _state["drawer"] is None:
        _state["drawer"] = AskMaivnDrawer()
    return _state["drawer"]


def mount(form, title, starters=None, context=None):
    """Move the shared drawer into ``form``'s shell and name the page it is on."""
    from anvil.js import get_dom_node

    panel = drawer()
    panel.remove_from_parent()
    form.add_component(panel, slot="assistant")
    panel.attach(get_dom_node(form).querySelector(".maivn-shell"))
    panel.set_page(title, starters, context)
    panel._sync()
    return panel


def _storage():
    try:
        from anvil.js import window

        return window.sessionStorage
    except Exception:
        return None


def _load_thread():
    """The conversation survives a reload of this tab, never another tab or browser."""
    store = _storage()
    try:
        saved = json.loads(store.getItem(_STORE_KEY) or "[]") if store is not None else []
    except Exception:
        return []
    return [m for m in saved if isinstance(m, dict) and m.get("role") in ("user", "assistant")]


def _save_thread(messages):
    store = _storage()
    if store is None:
        return
    try:
        store.setItem(_STORE_KEY, json.dumps(list(messages)[-20:]))
    except Exception:
        pass  # Storage can be full or disabled; the drawer still works without it.
