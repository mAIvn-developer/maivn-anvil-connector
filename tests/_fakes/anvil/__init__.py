"""Test/type double for the Anvil client API.

This package is the project's `anvil` resolution source for both pytest (runtime
behaviour) and basedpyright (types). It mirrors the *real* Anvil API surface the
connector uses so the type checker validates component usage; at Anvil runtime
the genuine `anvil` package is provided by the platform and this double is never
loaded. The form smoke tests instantiate every form against these classes, so
the doubles enforce the real Anvil contract where it bites: constructors accept
only properties (event handlers go through ``set_event_handler``), and
``init_components`` exists only on the ``_anvil_designer`` templates.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

# MARK: Component model

_COMMON_PROPERTY_NAMES = frozenset({"role", "visible", "enabled", "tag"})


class Component:
    """Base Anvil component: a property bag with the shared component methods."""

    role: str | None
    visible: bool
    enabled: bool
    tag: Any

    def __init__(self, **properties: Any) -> None:
        # Real Anvil rejects unknown constructor kwargs — notably event handlers
        # like ``click``, which must be wired via ``set_event_handler``.
        unexpected = sorted(set(properties) - _COMMON_PROPERTY_NAMES)
        if unexpected:
            names = ", ".join(repr(name) for name in unexpected)
            msg = f"{type(self).__name__} got unexpected keyword argument(s): {names}"
            raise TypeError(msg)
        self.role = properties.get("role")

    # NOTE: deliberately no ``init_components`` here. In real Anvil it exists only
    # on the designer-generated ``_anvil_designer`` templates (faked by the
    # ``anvil_designer`` meta-path finder), not on raw components — defining it on
    # Component would mask forms that subclass a raw container by mistake.

    def add_component(
        self,
        component: Component,
        *,
        slot: str | None = None,
        index: int | None = None,
        **layout: Any,
    ) -> None: ...

    def set_event_handler(self, event_name: str, handler: Callable[..., Any]) -> None:
        # Like Anvil, one handler per event, called synchronously by raise_event.
        self.__dict__.setdefault("_fake_handlers", {})[event_name] = handler

    def raise_event(self, event_name: str, **event_args: Any) -> None:
        handler = self.__dict__.get("_fake_handlers", {}).get(event_name)
        if handler is not None:
            handler(**event_args)

    def clear(self) -> None: ...

    def remove_from_parent(self) -> None: ...


class Container(Component):
    """Layout container base."""


class ColumnPanel(Container): ...


class FlowPanel(Container):
    align: str
    spacing: str

    def __init__(self, *, align: str = "left", spacing: str = "small", **properties: Any) -> None:
        super().__init__(**properties)
        self.align = align
        self.spacing = spacing


class Label(Component):
    text: str

    def __init__(self, *, text: str = "", role: str | None = None, **properties: Any) -> None:
        super().__init__(role=role, **properties)
        self.text = text


class Button(Component):
    text: str
    align: str
    icon: str
    icon_align: str

    def __init__(
        self,
        *,
        text: str = "",
        role: str | None = None,
        align: str = "center",
        icon: str = "",
        icon_align: str = "left",
        **properties: Any,
    ) -> None:
        super().__init__(role=role, **properties)
        self.text = text
        self.align = align
        self.icon = icon
        self.icon_align = icon_align


class TextBox(Component):
    text: str

    def __init__(
        self, *, placeholder: str = "", text: str = "", role: str | None = None, **properties: Any
    ) -> None:
        super().__init__(role=role, **properties)
        self.text = text


class TextArea(Component):
    text: str

    def __init__(
        self, *, placeholder: str = "", text: str = "", role: str | None = None, **properties: Any
    ) -> None:
        super().__init__(role=role, **properties)
        self.text = text


class FileLoader(Component):
    files: list[Any]
    text: str
    icon: str
    icon_align: str

    def __init__(
        self, *, multiple: bool = False, role: str | None = None, **properties: Any
    ) -> None:
        super().__init__(role=role, **properties)
        self.files = []

    def clear(self) -> None: ...


class Timer(Component):
    interval: float

    def __init__(self, *, interval: float = 0, **properties: Any) -> None:
        super().__init__(**properties)
        self.interval = interval


class DropDown(Component):
    items: list[Any]
    selected_value: Any

    def __init__(self, *, items: list[Any] | None = None, **properties: Any) -> None:
        super().__init__(**properties)
        self.items = items or []
        self.selected_value = None


class HtmlTemplate(Component):
    html: str

    def __init__(self, *, html: str = "", **properties: Any) -> None:
        super().__init__(**properties)
        self.html = html


def open_form(form: str | Component, *args: Any, **kwargs: Any) -> Component: ...


class RadioButton(Component):
    text: str
    selected: bool

    def __init__(
        self,
        *,
        text: str = "",
        group_name: str = "",
        role: str | None = None,
        **properties: Any,
    ) -> None:
        super().__init__(role=role, **properties)
        self.text = text
        self.group_name = group_name
        self.selected = False


class BlobMedia:
    def __init__(self, content_type: str = "", content: bytes = b"", name: str = "") -> None:
        self.content_type = content_type
        self.name = name
        self.length = len(content)
        self._content = content

    def get_bytes(self) -> bytes:
        return self._content
