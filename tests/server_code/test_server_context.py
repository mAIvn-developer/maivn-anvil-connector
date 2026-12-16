from __future__ import annotations

import contextvars
import threading
from concurrent.futures import ThreadPoolExecutor

import pytest


def _sdk_thread(function, *args):
    """Mirror asyncio.to_thread's ContextVar propagation without an event loop."""
    context = contextvars.copy_context()
    with ThreadPoolExecutor(max_workers=1) as executor:
        return executor.submit(context.run, function, *args).result(timeout=2)


def test_sdk_callbacks_run_on_anvil_thread_with_their_context():
    from maivn_anvil_connector import gateway, server_context

    owner = threading.get_ident()
    marker = contextvars.ContextVar("sdk_callback_marker", default="owner")

    @gateway.on_anvil_server
    def native_tool(value):
        assert threading.get_ident() == owner
        assert marker.get() == "sdk"
        return value + 1

    def source():
        assert threading.get_ident() != owner
        marker.set("sdk")
        yield _sdk_thread(native_tool, 6)

    assert list(server_context.stream(source)) == [7]
    assert marker.get() == "owner"


def test_callback_exception_returns_to_sdk_and_stream_closes():
    from maivn_anvil_connector import gateway, server_context

    closed = threading.Event()

    @gateway.on_anvil_server
    def native_tool():
        raise ValueError("native failure")

    def source():
        try:
            yield _sdk_thread(native_tool)
        finally:
            closed.set()

    with pytest.raises(ValueError, match="native failure"):
        list(server_context.stream(source))
    assert closed.is_set()


def test_close_releases_an_sdk_callback_waiting_for_native_dispatch():
    from maivn_anvil_connector import gateway, server_context

    callback_started = threading.Event()
    closed = threading.Event()

    @gateway.on_anvil_server
    def native_tool():
        pytest.fail("a closed bridge must not execute a queued callback")

    def source():
        try:
            yield 1
            callback_started.set()
            native_tool()
        finally:
            closed.set()

    stream = server_context.stream(source)
    assert next(stream) == 1
    assert callback_started.wait(1)
    stream.close()
    assert closed.wait(1)


def test_native_decorator_is_direct_outside_an_sdk_stream():
    from maivn_anvil_connector import gateway

    owner = threading.get_ident()

    @gateway.on_anvil_server
    def native_tool():
        return threading.get_ident()

    assert native_tool() == owner


def test_buffered_output_is_flushed_before_servicing_native_callback():
    from maivn_anvil_connector import gateway, server_context

    order = []

    @gateway.on_anvil_server
    def native_tool():
        order.append("native callback")
        return 2

    def source():
        yield 1
        yield native_tool()

    assert list(server_context.stream(source, before_callback=lambda: order.append("flush"))) == [
        1,
        2,
    ]
    assert order == ["flush", "native callback"]
