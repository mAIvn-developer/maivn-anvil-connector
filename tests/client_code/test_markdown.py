from __future__ import annotations

from maivn_anvil_connector.markdown import escape_html, render_markdown


def test_escape_html_neutralizes_tags() -> None:
    assert escape_html('<script>&"') == "&lt;script&gt;&amp;&quot;"


def test_render_wraps_paragraphs() -> None:
    html = render_markdown("hello world")
    assert html == "<p>hello world</p>"


def test_render_separates_double_newline_paragraphs() -> None:
    html = render_markdown("one\n\ntwo")
    assert html == "<p>one</p><p>two</p>"


def test_render_fenced_code_block() -> None:
    html = render_markdown("intro\n\n```\nx = 1\n```")
    assert '<pre class="maivn-code"><code>x = 1</code></pre>' in html
    assert "<p>intro</p>" in html


def test_render_escapes_inside_code() -> None:
    html = render_markdown("```\n<b>\n```")
    assert "&lt;b&gt;" in html


def test_markdown_citations_allow_only_web_links():
    html = render_markdown("[Guide](https://developer.maivn.io/docs?a=1&b=2)")
    assert '<a href="https://developer.maivn.io/docs?a=1&amp;b=2"' in html
    assert 'rel="noopener noreferrer"' in html
    assert "<a " not in render_markdown("[unsafe](javascript:alert(1))")
    assert "<script>" not in render_markdown("[<script>](https://example.com)")


def test_streamed_links_are_not_clickable():
    text = "[Source](https://developer.maivn.io/docs)"
    assert "<a " not in render_markdown(text, links=False)
    assert "<a " in render_markdown(text)


def test_docs_answer_formats_inline_code_bold_and_sources_safely():
    html = render_markdown(
        'Use **App Secrets** and `config.configure("<key>")`.\n\n'
        "Sources:\n- [Guide](https://example.com)\n- **Reference**"
    )
    assert "<strong>App Secrets</strong>" in html
    assert "<code>config.configure(&quot;&lt;key&gt;&quot;)</code>" in html
    assert "<ul><li><a " in html
    assert "</li><li><strong>Reference</strong></li></ul>" in html
    assert "<strong>" not in render_markdown("`**literal**`")


def _text(html):
    """The code as a reader copies it: highlighting spans removed."""
    import re

    return re.sub(r"</?span[^>]*>", "", html)


def test_language_marker_is_not_part_of_copyable_code():
    assert "<code>x = 1</code>" in _text(render_markdown("```python\nx = 1\n```"))


def test_python_fences_are_highlighted_and_other_languages_stay_plain():
    html = render_markdown('```python\ndef run(x=None):\n    return "ok"  # done\n```')
    assert '<span class="maivn-tok-keyword">def</span>' in html
    assert '<span class="maivn-tok-name">run</span>' in html
    assert '<span class="maivn-tok-constant">None</span>' in html
    assert '<span class="maivn-tok-string">&quot;ok&quot;</span>' in html
    assert '<span class="maivn-tok-comment"># done</span>' in html
    assert "maivn-tok" not in render_markdown('```json\n{"def": 1}\n```')


def test_structured_markdown_and_escaping():
    html = render_markdown(
        "# Title\n\n1. First\n2. **Second**\n\n> & <tag>\n\n"
        "| Name | Value |\n| --- | --- |\n| <img> | `x` |"
    )
    assert "<h1>Title</h1>" in html
    assert "<ol><li>First</li><li><strong>Second</strong></li></ol>" in html
    assert "<blockquote>&amp; &lt;tag&gt;</blockquote>" in html
    assert '<table class="maivn-table">' in html
    assert "<td>&lt;img&gt;</td><td><code>x</code></td>" in html


def test_code_label_and_copy_read_from_dom_not_source():
    html = render_markdown('```python\n<img onerror="evil()">\n```')
    assert '<span class="maivn-code-language">python</span>' in html
    assert 'class="maivn-copy-code"' in html
    assert "&lt;img onerror=&quot;evil()&quot;&gt;" in _text(html)
    assert "<img" not in html


def test_unsafe_link_characters_and_streamed_table_links():
    assert "<a " not in render_markdown("[bad](https://example.com/\\evil)")
    text = "| Link | Value |\n| --- | --- |\n| [Docs](https://example.com) | ok |"
    assert "<a " not in render_markdown(text, links=False)
    assert "<a " in render_markdown(text)


def test_unfinished_code_fence_preserves_indentation_during_streaming():
    html = render_markdown("*Note*\n\n```python\n    print('<safe>')", links=False)
    assert "<em>Note</em>" in html
    assert "<code>    print('&lt;safe&gt;')</code>" in _text(html)
    assert "```" not in html
