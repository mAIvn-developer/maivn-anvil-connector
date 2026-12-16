from __future__ import annotations

from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]


def test_instrument_identity_and_responsive_styles() -> None:
    css = (_ROOT / "theme/assets/theme.css").read_text(encoding="utf-8")
    for token in ("var(--console", "var(--void", "var(--ignition", "var(--signal", "Inter"):
        assert token in css
    assert "prefers-reduced-motion" in css
    assert "@media (max-width: 600px)" in css


def test_signup_link_uses_developer_portal_route() -> None:
    shell = (_ROOT / "theme/assets/standard-page.html").read_text(encoding="utf-8")
    assert (
        "https://developer.maivn.io/signup?utm_source=anvil&amp;utm_medium=connector&amp;utm_campaign=anvil_dependency"
        in shell
    )
    assert 'href="https://maivn.io"' in shell
