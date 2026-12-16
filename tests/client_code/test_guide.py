from __future__ import annotations

import importlib


def test_guide_sections_and_python_examples() -> None:
    guide = importlib.import_module("maivn_anvil_connector.guide")
    html = guide.render_guide()
    for section, _, _, example in guide._SECTIONS:
        assert f'href="#{section}"' in html
        assert f'id="{section}"' in html
        if example:
            compile(guide.EXAMPLES[example], example, "exec")
    assert "maivn_events" in html and "maivn_io" in html
    assert "server_code/gateway.py" in html and "client_code/guide.py" in html
    assert "Clone from GitHub" in html and "can_use_agents" in html
    assert "mAIvn-developer/maivn-anvil-connector.git" in html
    assert "simulations" in html and "maivn==3.3.0" in html and "maivn-tools==3.1.0" in html
