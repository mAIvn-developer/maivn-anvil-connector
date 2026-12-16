"""Refresh the connector's public documentation snapshot from developer.maivn.io."""

from __future__ import annotations

import datetime
import html.parser
import json
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

BASE = "https://developer.maivn.io"
INDEX = BASE + "/docs"
MAX_BYTES = 2_000_000


class Page(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = set()
        self.title = ""
        self.text = []
        self._article = 0
        self._title = 0
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "a" and attrs.get("href"):
            self.links.add(attrs["href"])
        if tag == "article":
            self._article += 1
        if tag == "title":
            self._title += 1
        if self._article and tag in ("script", "style", "nav"):
            self._skip += 1
        if self._article and tag in ("p", "pre", "h1", "h2", "h3", "li", "br"):
            self.text.append("\n")

    def handle_endtag(self, tag):
        if self._skip and tag in ("script", "style", "nav"):
            self._skip -= 1
        if tag == "article" and self._article:
            self._article -= 1
        if tag == "title" and self._title:
            self._title -= 1

    def handle_data(self, data):
        if self._title:
            self.title += data
        if self._article and not self._skip:
            self.text.append(data)


class SameOrigin(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        validate_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def validate_url(url):
    parsed = urllib.parse.urlsplit(url)
    if (
        parsed.scheme != "https"
        or parsed.netloc != "developer.maivn.io"
        or not (parsed.path == "/docs" or parsed.path.startswith("/docs/"))
    ):
        raise ValueError("Documentation URL is outside the allowed origin or path")


def fetch(url):
    validate_url(url)
    opener = urllib.request.build_opener(SameOrigin())
    request = urllib.request.Request(url, headers={"User-Agent": "maivn-anvil-docs-snapshot/1.0"})
    with opener.open(request, timeout=30) as response:
        validate_url(response.geturl())
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Documentation page exceeds size limit")
    page = Page()
    page.feed(raw.decode("utf-8"))
    return page


def main():
    index = fetch(INDEX)
    urls = set()
    for link in index.links:
        url = urllib.parse.urljoin(INDEX, link)
        parts = urllib.parse.urlsplit(url)
        if (
            parts.scheme == "https"
            and parts.netloc == "developer.maivn.io"
            and parts.path.startswith("/docs/")
        ):
            urls.add(BASE + parts.path.rstrip("/"))
    if not urls or len(urls) > 300:
        raise ValueError(f"Unexpected index count: {len(urls)}")

    def fetch_article(url):
        for attempt in range(3):
            try:
                page = fetch(url)
                text = "".join(page.text).strip()
                if len(text) < 80:
                    raise ValueError(f"No usable article extracted: {url}")
                return {"title": page.title.strip(), "url": url, "content": text}
            except (OSError, ValueError):
                if attempt == 2:
                    raise
        raise RuntimeError("Unreachable")

    documents = []
    with ThreadPoolExecutor(max_workers=4) as executor:
        futures = {executor.submit(fetch_article, url): url for url in sorted(urls)}
        for future in as_completed(futures):
            documents.append(future.result())
            if len(documents) % 20 == 0:
                print(f"Fetched {len(documents)}/{len(urls)} articles", flush=True)
    documents.sort(key=lambda doc: doc["url"])
    target = Path(__file__).resolve().parents[1] / "server_code" / "_docs_corpus.py"
    target.write_text(
        '"""Generated public documentation snapshot."""\n\nSNAPSHOT_DATE = '
        + json.dumps(datetime.date.today().isoformat())
        + "\nPROVENANCE = "
        + json.dumps("Live public developer.maivn.io/docs")
        + "\n# fmt: off\nDOCUMENTS = "
        + repr(documents)
        + "  # noqa: E501\n# fmt: on\n",
        encoding="utf-8",
        newline="\n",
    )
    print(f"Wrote {len(documents)} public documentation articles to {target}")


if __name__ == "__main__":
    main()
