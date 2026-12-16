from __future__ import annotations

from types import SimpleNamespace
from typing import Any


class Document:
    def __init__(self) -> None:
        self.styles: dict[str, Any] = {}
        self.head = SimpleNamespace(appendChild=self._append)

    def _append(self, node: Any) -> None:
        self.styles[node.id] = node

    def getElementById(self, name: str) -> Any:
        return self.styles.get(name)

    def createElement(self, name: str) -> Any:
        return SimpleNamespace(id="", textContent="")

    def querySelectorAll(self, selector: str) -> list[Any]:
        return []

    def querySelector(self, selector: str) -> Any:
        return None


class Storage:
    def __init__(self) -> None:
        self.items: dict[str, str] = {}

    def getItem(self, key: str) -> str | None:
        return self.items.get(key)

    def setItem(self, key: str, value: str) -> None:
        self.items[key] = value


sessionStorage = Storage()


def addEventListener(name: str, handler: Any, options: Any = None) -> None: ...


document = Document()


def open(url: str, target: str = "_self", *args: Any) -> Any: ...


def scrollTo(options: dict[str, Any]) -> None: ...
