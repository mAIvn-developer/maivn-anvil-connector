# pyright: basic
"""Dependency-free, HTML-escaping Markdown subset for chat bubbles."""

import re


def escape_html(text):
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )


def _code_block(code, language):
    # Imported on first use: the highlighter itself imports escape_html from here.
    from .highlight import code_block

    return code_block(code, language)


_INLINE = re.compile(
    r"`([^`\n]+)`|\*\*([^*\n]+)\*\*|\[([^\]\n]+)\]\((https?://[^\s()]+)\)|\*([^*\n]+)\*"
)
_LIST = re.compile(r"^\s*(?:([-*+])\s+|(\d+)\.\s+)(.+)$")
_HEADING = re.compile(r"^(#{1,6})\s+(.+)$")
_DIVIDER = re.compile(r"^:?-{3,}:?$")
_LANGUAGE = re.compile(r"^[A-Za-z0-9+#._-]{1,30}$")


def _render_inline(text, links):
    out, position = [], 0
    for match in _INLINE.finditer(text):
        out.append(escape_html(text[position : match.start()]))
        if match.group(1) is not None:
            out.append("<code>" + escape_html(match.group(1)) + "</code>")
        elif match.group(2) is not None:
            out.append("<strong>" + escape_html(match.group(2)) + "</strong>")
        elif match.group(5) is not None:
            out.append("<em>" + escape_html(match.group(5)) + "</em>")
        elif links and not any(char in match.group(4) for char in ('"', "'", "`", "\\", "<", ">")):
            href, label = escape_html(match.group(4)), escape_html(match.group(3))
            out.append(f'<a href="{href}" target="_blank" rel="noopener noreferrer">{label}</a>')
        else:
            out.append(escape_html(match.group(0)))
        position = match.end()
    out.append(escape_html(text[position:]))
    return "".join(out)


def _cells(line):
    return [cell.strip() for cell in line.strip().strip("|").split("|")]


def _table_start(lines, i):
    if i + 1 >= len(lines) or "|" not in lines[i] or "|" not in lines[i + 1]:
        return False
    headers, divider = _cells(lines[i]), _cells(lines[i + 1])
    return (
        len(headers) >= 2
        and len(headers) == len(divider)
        and all(_DIVIDER.match(cell) for cell in divider)
    )


def _render_text(text, links):
    lines, out, i = text.split("\n"), [], 0
    while i < len(lines):
        line = lines[i].strip()
        if not line:
            i += 1
            continue
        if line in ("---", "***", "___"):
            out.append("<hr>")
            i += 1
            continue
        heading = _HEADING.match(line)
        item = _LIST.match(line)
        if _table_start(lines, i):
            headers = _cells(lines[i])
            i += 2
            rows = []
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                cells = _cells(lines[i])
                cells = (cells + [""] * len(headers))[: len(headers)]
                rows.append(
                    "<tr>"
                    + "".join("<td>" + _render_inline(c, links) + "</td>" for c in cells)
                    + "</tr>"
                )
                i += 1
            head = "".join("<th>" + _render_inline(c, links) + "</th>" for c in headers)
            out.append(
                '<div class="maivn-table-wrap"><table class="maivn-table"><thead><tr>'
                + head
                + "</tr></thead><tbody>"
                + "".join(rows)
                + "</tbody></table></div>"
            )
        elif heading:
            level = len(heading.group(1))
            out.append(f"<h{level}>" + _render_inline(heading.group(2), links) + f"</h{level}>")
            i += 1
        elif item:
            kind = "ul" if item.group(1) else "ol"
            items = []
            while i < len(lines):
                item = _LIST.match(lines[i])
                if not item or ("ul" if item.group(1) else "ol") != kind:
                    break
                items.append("<li>" + _render_inline(item.group(3), links) + "</li>")
                i += 1
            out.append("<" + kind + ">" + "".join(items) + "</" + kind + ">")
        elif line.startswith("> "):
            quote = []
            while i < len(lines) and lines[i].strip().startswith("> "):
                quote.append(lines[i].strip()[2:])
                i += 1
            out.append("<blockquote>" + _render_inline("\n".join(quote), links) + "</blockquote>")
        else:
            para = [line]
            i += 1
            while i < len(lines) and lines[i].strip():
                candidate = lines[i].strip()
                if (
                    _HEADING.match(candidate)
                    or _LIST.match(candidate)
                    or candidate.startswith("> ")
                    or _table_start(lines, i)
                ):
                    break
                para.append(candidate)
                i += 1
            out.append("<p>" + _render_inline("\n".join(para), links) + "</p>")
    return "".join(out)


def render_markdown(text, links=True):
    """Render a safe Markdown subset; links can be disabled while streaming."""
    # An unfinished fence is still code during streaming; preserve code indentation.
    parts = []
    buffer = []
    in_code = False
    for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if line.startswith("```"):
            parts.append((in_code, "\n".join(buffer)))
            buffer = [] if in_code else [line[3:]]
            in_code = not in_code
        else:
            buffer.append(line)
    parts.append((in_code, "\n".join(buffer)))
    out = []
    for is_code, part in parts:
        if not is_code:
            out.append(_render_text(part, links))
        else:
            code = part.strip("\n")
            first, separator, rest = code.partition("\n")
            language = ""
            if separator and _LANGUAGE.match(first):
                code, language = rest, first
            out.append(_code_block(code, language))
    return "".join(out)
