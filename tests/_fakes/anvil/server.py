from __future__ import annotations

import inspect
import secrets
from collections.abc import Callable
from typing import Any

_registry: dict[str, Callable[..., Any]] = {}
_background: list[tuple[str, tuple[Any, ...], dict[str, Any]]] = []
_tasks: dict[str, _Task] = {}


def callable(name_or_fn=None):  # noqa: A001
    """Mirror Anvil's @anvil.server.callable and @anvil.server.callable('name')."""

    def register(fn: Callable[..., Any], name: str) -> Callable[..., Any]:
        _registry[name] = fn
        return fn

    if inspect.isfunction(name_or_fn) or inspect.ismethod(name_or_fn):
        return register(name_or_fn, name_or_fn.__name__)

    def decorator(fn: Callable[..., Any]) -> Callable[..., Any]:
        rpc_name = name_or_fn if isinstance(name_or_fn, str) else fn.__name__
        return register(fn, rpc_name)

    return decorator


def background_task(fn: Callable[..., Any]) -> Callable[..., Any]:
    _registry[fn.__name__] = fn
    return fn


class _Task:
    def __init__(self, task_id: str) -> None:
        self.id = task_id
        self.killed = False

    def get_id(self) -> str:
        return self.id

    def kill(self) -> None:
        self.killed = True

    def get_termination_status(self) -> str | None:
        return "killed" if self.killed else None


def launch_background_task(name: str, *args: Any, **kwargs: Any) -> _Task:
    _background.append((name, args, kwargs))
    task = _Task(task_id=f"task-{len(_background)}")
    _tasks[task.get_id()] = task
    return task


def get_background_task(task_id: str) -> _Task:
    return _tasks[task_id]


def call(fn_name: str, *args: Any, **kwargs: Any) -> Any:
    """Client -> server RPC. Never invoked in tests (callers inject a fake)."""
    return _registry[fn_name](*args, **kwargs)


session: dict[str, Any] = {}


def get_session_id() -> str:
    return session.setdefault("_fake_session_id", secrets.token_urlsafe(16))


class AnvilWrappedError(Exception):
    pass


class _NoLoadingIndicator:
    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


no_loading_indicator = _NoLoadingIndicator()


def reset() -> None:
    _registry.clear()
    _background.clear()
    _tasks.clear()
    session.clear()
