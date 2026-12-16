from __future__ import annotations

from typing import Any

from maivn_anvil_connector.components.ActivityFeed import ActivityFeed
from maivn_anvil_connector.components.MaivnChatPanel import MaivnChatPanel
from maivn_anvil_connector.events import MaivnEvent


def test_activity_escapes_metadata_and_bounds_rendering_without_losing_count():
    feed: Any = ActivityFeed(expanded=True)
    event = MaivnEvent(
        1,
        "enrichment",
        "<private-looking text>",
        None,
        {
            "source": {"actor": "<actor>", "type": "enrichment"},
            "data": {"enrichment": {"phase": "memory_retrieved", "memory": {"hits": 3}}},
        },
    )
    for _ in range(101):
        feed.add_event(event)
    assert '<span class="maivn-feed-count">101</span>' in feed.html
    assert feed.html.count('class="maivn-feed-item"') == 100
    assert "Showing the latest 100" in feed.html
    assert "3 hits" in feed.html and "Memory retrieved" in feed.html
    assert "<actor>" not in feed.html and "&lt;actor&gt;" in feed.html
    assert "<private-looking text>" not in feed.html
    feed.add_event(MaivnEvent(102, "assistant_chunk", "reply", None, {}))
    assert feed._count == 101
    feed.reset()
    assert not feed.visible and feed._count == 0


def test_activity_labels_describe_files_and_questions_in_plain_language():
    feed: Any = ActivityFeed(expanded=True)
    for index, (kind, label) in enumerate(
        [
            ("artifact.available", "File ready"),
            ("interrupt_required", "Input requested"),
            ("artifact.validation_started", "Artifact validation started"),
        ]
    ):
        feed.add_event(MaivnEvent(index, kind, "", None, {}))
        assert feed._rows[-1]["label"] == label and label in feed.html


def test_panel_exposes_published_event_and_replaces_reevaluated_response():
    panel: Any = MaivnChatPanel()
    received = []
    panel.raise_event = lambda name, **values: received.append((name, values["event"]))
    enrichment = MaivnEvent(1, "enrichment", "Memory ready", None, {})
    panel._on_event(enrichment)
    assert received == [("event", enrichment)] and panel._feed.visible
    panel._on_chunk(MaivnEvent(2, "assistant_chunk", "superseded", None, {}))
    panel._on_chunk(
        MaivnEvent(
            3,
            "assistant_chunk",
            "revised",
            None,
            {
                "data": {"replace_content": True},
            },
        )
    )
    assert panel._current_text == "revised"
    assert "superseded" not in panel._transcript.html


def test_components_install_one_scoped_stylesheet(monkeypatch):
    from types import SimpleNamespace

    import anvil.js
    from maivn_anvil_connector import styles

    nodes = []
    roots = []
    document = SimpleNamespace(
        getElementById=lambda name: nodes[0] if nodes else None,
        createElement=lambda name: SimpleNamespace(),
        head=SimpleNamespace(appendChild=nodes.append),
    )
    monkeypatch.setattr(anvil.js.window, "document", document)
    monkeypatch.setattr(
        anvil.js,
        "get_dom_node",
        lambda component: SimpleNamespace(
            classList=SimpleNamespace(add=roots.append),
        ),
    )
    styles.ensure_styles(object())
    styles.ensure_styles(object())
    assert roots == ["maivn-ui", "maivn-ui"] and len(nodes) == 1
    assert nodes[0].id == "maivn-anvil-components-v2"
    assert ".maivn-ui" in nodes[0].textContent
    assert "<style>" not in nodes[0].textContent
