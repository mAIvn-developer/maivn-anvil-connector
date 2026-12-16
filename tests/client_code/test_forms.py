# pyright: strict
"""Smoke tests: every form constructs under the real Anvil template contract.

``init_components`` only exists on the designer-generated ``_anvil_designer``
templates (faked faithfully in conftest), so a form that subclasses a raw
container fails here exactly as it does in the browser — the regression these
tests pin down.
"""

from __future__ import annotations

import importlib
from types import SimpleNamespace
from typing import Any

import anvil
import pytest

_FORMS = [
    "Startup",
    "Home",
    "Docs",
    "AskDocs",
    "ComponentGallery",
    "Example_BasicChat",
    "Example_InterruptApproval",
    "Example_SwarmResearch",
    "components.ExampleCards",
    "components.InterruptPrompt",
    "components.Composer",
    "components.MaivnChatPanel",
    "components.ActivityFeed",
    "components.MessageList",
    "components.PoweredByBadge",
]


def _form_class(dotted: str) -> type[Any]:
    module = importlib.import_module(f"maivn_anvil_connector.{dotted}")
    name = dotted.rsplit(".", 1)[-1]
    form_cls: type[Any] = getattr(module, name)
    return form_cls


@pytest.mark.parametrize("dotted", _FORMS)
def test_form_instantiates(dotted: str) -> None:
    form = _form_class(dotted)()
    assert isinstance(form, anvil.Component)


def test_shell_forms_provide_nav() -> None:
    """Pages render inside standard-page.html, whose header calls nav()."""
    for dotted in ["Home", "Docs", "Example_BasicChat"]:
        form = _form_class(dotted)()
        form.nav("Docs")
        form.nav("NotAForm")  # unknown targets are ignored, not opened


def test_explore_replays_without_eating_a_draft_or_duplicating_the_question() -> None:
    page = importlib.import_module("maivn_anvil_connector.Home")._Explore()
    panel = page.panel
    sample = panel.history
    assert panel.demo and [turn["role"] for turn in sample] == ["user", "assistant"]
    assert not panel.busy
    panel.set_text("Unsent draft")
    page.replay()
    page.replay()
    assert panel.busy and panel.history == sample[:1]
    for _ in range(10):
        panel._on_tick()
    assert not panel.busy and panel.history == sample
    assert panel._composer.text == "Unsent draft"


def test_gallery_picker_only_runs_the_scripted_scenarios() -> None:
    module = importlib.import_module("maivn_anvil_connector.ComponentGallery")
    gallery = module.ComponentGallery()
    assert len(module._SCENARIOS) == 13
    assert module._SCENARIOS["JSON"][0] == "question_json"
    for name, (example, prompt) in module._SCENARIOS.items():
        assert f"<option>{name}</option>" in module._OPTIONS
        gallery.page.choose_scenario(name)
        assert gallery.panel.demo and gallery.panel.example == example
        assert gallery.panel._composer.text == prompt
    previous = gallery.panel
    gallery.page.choose_scenario("other")
    assert gallery.panel is previous


@pytest.mark.parametrize(("width", "expanded"), [(375, False), (1039, False), (1040, True)])
def test_example_source_starts_open_only_on_desktop(
    monkeypatch: pytest.MonkeyPatch, width: int, expanded: bool
) -> None:
    module = importlib.import_module("maivn_anvil_connector.showcase")
    monkeypatch.setattr(module.window, "innerWidth", width, raising=False)
    pages: list[Any] = []

    def mount_assistant(*args: Any) -> None:
        pass

    form = SimpleNamespace(add_component=pages.append, mount_assistant=mount_assistant)
    module.build_example(form, "a", "basic_chat", "title", "summary", "server", "hi")
    html = pages[0].html
    assert ('<details class="maivn-source" open>' in html) is expanded
    assert html.index('data-side="client"') < html.index('data-side="server"')


@pytest.mark.parametrize(
    ("page", "key"),
    [
        ("Example_BasicChat", "basic_chat"),
        ("Example_InterruptApproval", "approval"),
        ("Example_SwarmResearch", "research"),
    ],
)
def test_copyable_examples_include_setup_and_matching_agent_keys(
    page: str, key: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    module = importlib.import_module("maivn_anvil_connector." + page)
    layout = importlib.import_module("maivn_anvil_connector.showcase")
    args: dict[str, Any] = {}

    def capture(form: Any, **kwargs: Any) -> None:
        args.update(kwargs)

    monkeypatch.setattr(module, "build_example", capture)
    _form_class(page)()
    assert args["agent_key"] == key
    client = layout._client_source(args["agent_key"])
    server = layout._server_source(args["server"])
    assert f'agent_key="{key}"' in client and f'"{key}"' in server
    assert server.index("config.configure(") < server.index("gateway.create_")
    assert "authorize=" in server and "MAIVN_API_KEY" not in client
    compile(client, page + " form", "exec")
    compile(server, page + " server", "exec")


def test_example_cards_support_host_navigation_and_open_the_dependency_form(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    module = importlib.import_module("maivn_anvil_connector.components.ExampleCards")
    opened: list[Any] = []
    selected: list[tuple[str, str]] = []
    monkeypatch.setattr(module, "open_form", opened.append)
    cards = module.ExampleCards(open_examples=False)

    def record(name: str, example: str) -> None:
        selected.append((name, example))

    cards.raise_event = record
    cards.launch("Example_BasicChat")
    cards.launch("NotAForm")
    assert selected == [("select", "basic_chat")] and not opened
    cards.open_examples = True
    cards.launch("Example_InterruptApproval")
    assert selected[-1] == ("select", "interrupt_approval")
    assert isinstance(opened[0], module.Example_InterruptApproval)


def test_template_applies_yaml_container_properties() -> None:
    prompt = _form_class("components.InterruptPrompt")()
    assert prompt.role == "maivn-interrupt"


@pytest.mark.parametrize("input_type", ["text", "boolean", "choice"])
def test_interrupt_prompt_variants(input_type: str) -> None:
    spec: dict[str, Any] = {"prompt": "Approve?", "input_type": input_type}
    if input_type == "choice":
        spec["choices"] = ["a", "b"]
    prompt = _form_class("components.InterruptPrompt")(spec=spec)
    assert isinstance(prompt, anvil.Component)


def test_showcase_uses_explicit_demo_mode() -> None:
    from maivn_anvil_connector import showcase

    captured: dict[str, Any] = {}
    original = showcase.MaivnChatPanel
    try:

        def panel(**kwargs: Any) -> Any:
            captured.update(kwargs)
            label: Any = anvil.Label()

            def set_text(text: str) -> None:
                captured["text"] = text

            label.set_text = set_text
            return label

        showcase.MaivnChatPanel = panel
        _form_class("Example_BasicChat")()
    finally:
        showcase.MaivnChatPanel = original
    assert captured["demo"] is True
    assert captured["example"] == "basic_chat"
    assert captured["text"] == "What can I build with mAIvn?"


def test_guide_describes_server_credentials_and_authorized_actions() -> None:
    guide = importlib.import_module("maivn_anvil_connector.Docs")._GUIDE

    assert "config.resolve_api_key()" in guide
    assert "authorize=" in guide
    assert "Whatever an action returns, the browser sees" in guide
    assert "demo=True" in guide


def test_ask_drawer_uses_the_live_assistant_and_names_the_page(monkeypatch: Any) -> None:
    module = importlib.import_module("maivn_anvil_connector.assistant")
    captured: dict[str, Any] = {}
    original = module.MaivnChatPanel

    def panel(**kwargs: Any) -> Any:
        captured.update(kwargs)
        return original(**kwargs)

    monkeypatch.setattr(module, "MaivnChatPanel", panel)
    monkeypatch.setitem(module._state, "drawer", None)
    drawer: Any = module.drawer()
    assert captured["agent_key"] == "ask_maivn_docs"
    assert captured["demo"] is False and captured["allow_attachments"] is False
    drawer.set_page("Components", ["How do I restyle these?"])
    assert "Components" in drawer._reading.html
    assert "How do I restyle these?" in drawer._starter_list.html
    drawer.set_page("Integration guide", context=lambda: "Integration guide › 7. Approval")
    assert drawer._panel._context_provider() == "Integration guide › 7. Approval"


def test_narrow_assistant_gives_keyboard_control_to_the_drawer(monkeypatch: Any) -> None:
    module = importlib.import_module("maivn_anvil_connector.assistant")

    class Attributes(dict[str, str]):
        def setAttribute(self, name: str, value: str) -> None:
            self[name] = value

        def removeAttribute(self, name: str) -> None:
            self.pop(name, None)

    page = Attributes()
    launcher = Attributes()

    class Shell(Attributes):
        def querySelector(self, selector: str) -> Attributes | None:
            return {".maivn-page": page, ".maivn-ask-launcher": launcher}.get(selector)

    drawer = module.AskMaivnDrawer()
    drawer._shell = Shell()
    monkeypatch.setitem(module._state, "open", True)
    drawer._narrow = SimpleNamespace(matches=True)
    drawer._sync()
    assert "inert" in page and launcher["aria-expanded"] == "true"

    drawer._narrow.matches = False
    drawer._sync()
    assert "inert" not in page and launcher["aria-expanded"] == "true"

    monkeypatch.setitem(module._state, "open", False)
    drawer._sync()
    assert drawer._shell["data-assistant"] == "closed" and launcher["aria-expanded"] == "false"


def test_drawer_checks_setup_once_on_open_without_starting_a_run(monkeypatch: Any) -> None:
    module = importlib.import_module("maivn_anvil_connector.assistant")
    calls: list[str] = []

    def check(name: str) -> dict[str, Any]:
        calls.append(name)
        return {"issues": []}

    monkeypatch.setattr(module, "server_call", check)
    monkeypatch.setitem(module._state, "open", False)
    drawer = module.AskMaivnDrawer()
    drawer._check_setup()
    assert not calls and drawer._setup_timer.interval == 0
    drawer.open()
    assert drawer._setup_timer.interval > 0
    drawer._setup_timer.raise_event("tick")
    drawer.close()
    drawer.open()
    drawer._check_setup()
    assert drawer._setup_timer.interval == 0 and not drawer._panel.busy
    assert calls == ["maivn_connector_status"]


def test_setup_never_competes_with_send_or_blocks_a_later_question(monkeypatch: Any) -> None:
    module = importlib.import_module("maivn_anvil_connector.assistant")
    calls: list[str] = []

    def offline(name: str) -> None:
        calls.append(name)
        raise RuntimeError("offline")

    monkeypatch.setattr(module, "server_call", offline)
    monkeypatch.setitem(module._state, "open", True)
    drawer = module.AskMaivnDrawer()
    drawer._panel._run = {"started": 0}
    drawer._check_setup()
    assert not calls
    drawer._panel._run = None
    drawer._check_setup()
    assert calls == ["maivn_connector_status"]
    assert not drawer._panel.busy


def test_every_page_carries_the_drawer(monkeypatch: Any) -> None:
    module = importlib.import_module("maivn_anvil_connector.assistant")
    monkeypatch.setitem(module._state, "drawer", None)
    _form_class("Home")()
    first = module.drawer()
    assert first._page == "Explore"
    _form_class("ComponentGallery")()
    assert module.drawer() is first and first._page == "Components"


def test_startup_routes_known_guide_citations(monkeypatch: Any) -> None:
    module = importlib.import_module("maivn_anvil_connector.Startup")
    opened: list[tuple[Any, ...]] = []

    def record_open(*args: Any, **kwargs: Any) -> None:
        opened.append((args, kwargs))

    monkeypatch.setattr(anvil, "get_url_hash", lambda: "guide/actions", raising=False)
    monkeypatch.setattr(module, "open_form", record_open)
    module.Startup()
    assert opened == [(("Docs",), {"anchor": "actions"})]
    monkeypatch.setattr(anvil, "get_url_hash", lambda: "actions")
    module.Startup()
    assert opened[-1] == (("Docs",), {"anchor": "actions"})
    monkeypatch.setattr(anvil, "get_url_hash", lambda: "guide/unknown")
    module.Startup()
    assert opened[-1] == (("Home",), {})
    for route, form in (
        ("gallery", "ComponentGallery"),
        ("examples/chat", "Example_BasicChat"),
        ("examples/approval", "Example_InterruptApproval"),
        ("examples/swarm", "Example_SwarmResearch"),
        ("guide", "Docs"),
    ):
        monkeypatch.setattr(anvil, "get_url_hash", lambda current=route: current)
        module.Startup()
        assert opened[-1] == ((form,), {})
