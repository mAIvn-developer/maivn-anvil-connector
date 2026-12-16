# pyright: basic
"""Dependency-free Python highlighting that reads like the Anvil code editor.

Skulpt-safe (no annotations/typing). One pass over the source, no regular
expressions, so a half-streamed snippet can never stall the browser. The
output is escaped HTML; the token classes are styled in ``styles.py``.
"""

from .markdown import escape_html

_KEYWORDS = set(
    (
        "False None True and as assert async await break class continue def del elif else "
        "except finally for from global if import in is lambda nonlocal not or pass raise "
        "return try while with yield"
    ).split()
)
_BUILTINS = set(
    (
        "abs all any bool dict enumerate filter float format getattr hasattr id input int "
        "isinstance iter len list map max min next open print range repr round set setattr "
        "sorted str sum super tuple type zip"
    ).split()
)
_CONSTANTS = ("True", "False", "None")
_PREFIXES = "rbfuRBFU"
_NAME_START = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_"
_NAME = _NAME_START + "0123456789"
_NUMBER = "0123456789abcdefABCDEFxXoOjJ_."
_PYTHON = ("python", "py", "python3")


def is_python(language):
    return (language or "").strip().lower() in _PYTHON


def _span(kind, text):
    return '<span class="maivn-tok-' + kind + '">' + escape_html(text) + "</span>"


def _string_end(code, start):
    """Index just past the string literal whose opening quote is at ``start``."""
    quote = code[start]
    triple = code[start : start + 3] == quote * 3
    closing = quote * 3 if triple else quote
    i = start + len(closing)
    while i < len(code):
        if code[i] == "\\":
            i += 2
            continue
        if code[i : i + len(closing)] == closing:
            return i + len(closing)
        if code[i] == "\n" and not triple:
            return i  # An unterminated one-line string stops at the line end.
        i += 1
    return len(code)


def highlight_python(code):
    out, plain, i, size = [], [], 0, len(code)
    previous_word = ""

    def flush():
        if plain:
            out.append(escape_html("".join(plain)))
            del plain[:]

    while i < size:
        char = code[i]
        if char == "#":
            end = code.find("\n", i)
            end = size if end < 0 else end
            flush()
            out.append(_span("comment", code[i:end]))
            i = end
            continue
        if char in "\"'":
            end = _string_end(code, i)
            flush()
            out.append(_span("string", code[i:end]))
            i, previous_word = end, ""
            continue
        if char in _NAME_START:
            end = i + 1
            while end < size and code[end] in _NAME:
                end += 1
            word = code[i:end]
            # r"..." / f'...' / rb"""...""": the prefix belongs to the string.
            if (
                end < size
                and code[end] in "\"'"
                and len(word) <= 2
                and all(letter in _PREFIXES for letter in word)
            ):
                end = _string_end(code, end)
                flush()
                out.append(_span("string", code[i:end]))
                i, previous_word = end, ""
                continue
            after_dot = i > 0 and code[i - 1] == "."
            called = code[end : end + 1] == "("
            if word in _CONSTANTS and not after_dot:
                flush()
                out.append(_span("constant", word))
            elif word in _KEYWORDS and not after_dot:
                flush()
                out.append(_span("keyword", word))
            # The editor colours what a line defines or calls on an object:
            # "def name", "class Name" and ".method(", but not a bare "helper(".
            elif (
                previous_word in ("def", "class")
                or (after_dot and called)
                or (word in _BUILTINS and not after_dot and called)
            ):
                flush()
                out.append(_span("name", word))
            else:
                plain.append(word)
            i, previous_word = end, word
            continue
        if char in "0123456789" and (i == 0 or code[i - 1] not in _NAME):
            end = i + 1
            while end < size and code[end] in _NUMBER:
                end += 1
            flush()
            out.append(_span("number", code[i:end]))
            i, previous_word = end, ""
            continue
        if char == "*":
            end = i + 2 if code[i : i + 2] == "**" else i + 1
            flush()
            out.append(_span("operator", code[i:end]))
            i, previous_word = end, ""
            continue
        plain.append(char)
        if char not in " \t":
            previous_word = ""
        i += 1
    flush()
    return "".join(out)


def render_code(code, language=""):
    """Escaped HTML for a code block: coloured when it is Python, plain otherwise."""
    return highlight_python(code) if is_python(language) else escape_html(code)


# MARK: code blocks, marked client or server the way the Anvil editor marks them

_SERVER_MARKERS = (
    "@anvil.server.",
    "anvil.secrets",
    "anvil.server.launch_background_task",
    "gateway.",
    "config.configure",
    "app_tables",
    "registry.",
    "anvil.users.get_user",
    "from maivn import",
    "docs_assistant",
    "make_anvil_interrupt_handler",
    "media_list_to_attachments",
)
_CLIENT_MARKERS = (
    "self.add_component",
    "self.init_components",
    "open_form(",
    ".components.",
    "anvil.js",
    "MaivnClient",
    "MaivnSession(",
    "anvil.server.call(",
    "set_event_handler",
    "FileLoader",
)
_SIDES = {"client": "Client code", "server": "Server code"}


def code_side(code):
    """``"client"`` (form code), ``"server"`` (Server Module code) or ``None`` if unclear."""
    server = any(marker in code for marker in _SERVER_MARKERS)
    client = any(marker in code for marker in _CLIENT_MARKERS)
    if server == client:
        return None
    return "server" if server else "client"


_COPY = (
    '<button type="button" class="maivn-copy-code" aria-label="Copy code" '
    'onclick="if(!navigator.clipboard){'
    "this.textContent=&quot;Select code to copy&quot;;"
    "return} navigator.clipboard.writeText(this.closest(&quot;.maivn-code-block&quot;)"
    ".querySelector(&quot;code&quot;).textContent).then(()=&gt;"
    "{this.textContent=&quot;Copied&quot;},()=&gt;"
    '{this.textContent=&quot;Select code to copy&quot;})">Copy</button>'
)


def code_block(code, language="python", side=None):
    """A complete code block: label, copy control, line numbers and highlighted code.

    ``side`` is ``"client"``, ``"server"`` or ``None``; Python code that does not say
    is classified from what it uses. The bar colour and label follow Anvil's editor.
    """
    code = code.rstrip("\n")  # A trailing newline would number an empty last line.
    python = is_python(language)
    if side is None and python:
        side = code_side(code)
    label = _SIDES.get(side) or (language.strip() if language else "")
    numbers = "\n".join(str(n) for n in range(1, code.count("\n") + 2))
    return (
        '<div class="maivn-code-block"'
        + (' data-side="' + side + '"' if side in _SIDES else "")
        + '><div class="maivn-code-toolbar">'
        + ('<span class="maivn-code-language">' + escape_html(label) + "</span>" if label else "")
        + _COPY
        + '</div><div class="maivn-code-body"><pre class="maivn-code-gutter" aria-hidden="true">'
        + numbers
        + '</pre><pre class="maivn-code"><code>'
        + render_code(code, language)
        + "</code></pre></div></div>"
    )
