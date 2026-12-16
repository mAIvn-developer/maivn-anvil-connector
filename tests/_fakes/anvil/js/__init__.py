from __future__ import annotations

from typing import Any

from . import window as window


def call_js(fn_name: str, *args: Any) -> Any: ...


def get_dom_node(component: Any) -> Any:
    class ClassList:
        def add(self, name: str) -> None: ...

    class Node:
        classList = ClassList()

        def setAttribute(self, name: str, value: str) -> None: ...

        def querySelector(self, selector: str) -> None:
            return None

    return Node()
