# pyright: basic
"""The 24-pixel line icon every component draws its glyphs in. Skulpt-safe."""

_SVG = (
    '<svg viewBox="0 0 24 24" width="{size}" height="{size}" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    "{body}</svg>"
)


def svg_icon(body, size=14):
    """``body`` (SVG shapes on a 24-pixel grid) drawn as a ``size``-pixel stroke icon."""
    return _SVG.format(size=size, body=body)
