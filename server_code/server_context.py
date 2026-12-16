"""Keep Anvil operations on their owning server thread while the SDK streams.

SDK tools and input handlers run on SDK worker threads. ``on_anvil_server``
marshals a synchronous callback back to the native Anvil background task, without
copying or depending on Anvil's private call-context implementation.
"""

import contextvars
import functools
import queue
import threading
from concurrent.futures import Future, TimeoutError

_current = contextvars.ContextVar("maivn_anvil_dispatcher")
_WAIT_SECONDS = 0.1


class _Dispatcher:
    def __init__(self):
        self.owner = threading.get_ident()
        self.items = queue.Queue(maxsize=64)
        self.stopped = threading.Event()

    def put(self, kind, value):
        while not self.stopped.is_set():
            try:
                self.items.put((kind, value), timeout=_WAIT_SECONDS)
                return True
            except queue.Full:
                pass
        return False

    def call(self, function, args, kwargs):
        if self.stopped.is_set():
            raise RuntimeError("The Anvil server context is closed")
        if threading.get_ident() == self.owner:
            return function(*args, **kwargs)
        result = Future()
        self.put("call", (contextvars.copy_context(), function, args, kwargs, result))
        while not self.stopped.is_set():
            try:
                return result.result(timeout=_WAIT_SECONDS)
            except TimeoutError:
                if result.done():
                    # The callback itself may have raised TimeoutError.
                    return result.result()
        raise RuntimeError("The Anvil server context is closed")


def on_anvil_server(function):
    """Run a synchronous SDK tool on its native Anvil server task thread.

    Place this immediately above a tool function, below ``@agent.toolify()``.
    Materialize Data Table results inside the function before returning them.
    Calls made directly from normal Anvil server code execute normally.
    """

    @functools.wraps(function)
    def wrapped(*args, **kwargs):
        dispatcher = _current.get(None)
        if dispatcher is None:
            return function(*args, **kwargs)
        return dispatcher.call(function, args, kwargs)

    return wrapped


def stream(factory, *, before_callback=None, flush_timeout=None):
    """Yield a worker-owned SDK stream while servicing native Anvil callbacks.

    The caller must close this iterator when stopping early. Callback waiters are
    released on close, and the daemon worker gets a bounded cleanup wait. An
    upstream operation that ignores cancellation may outlive that wait.
    """
    dispatcher = _Dispatcher()
    token = _current.set(dispatcher)

    def produce():
        source = None
        try:
            source = iter(factory())
            for item in source:
                if not dispatcher.put("event", item):
                    break
        except BaseException as exc:
            dispatcher.put("error", exc)
        finally:
            try:
                close = getattr(source, "close", None)
                if callable(close):
                    close()
            except BaseException as exc:
                dispatcher.put("error", exc)
            finally:
                dispatcher.put("done", None)

    context = contextvars.copy_context()
    worker = threading.Thread(
        target=lambda: context.run(produce), name="maivn-anvil-stream", daemon=True
    )
    try:
        worker.start()
        while True:
            # Flush on the Anvil task thread even if no further SDK event arrives.
            timeout = (
                flush_timeout()
                if flush_timeout is not None and before_callback is not None
                else None
            )
            try:
                kind, value = dispatcher.items.get(timeout=timeout)
            except queue.Empty:
                if before_callback is not None:
                    before_callback()
                continue
            if kind == "event":
                yield value
            elif kind == "error":
                raise value
            elif kind == "done":
                return
            else:
                context, function, args, kwargs, result = value
                try:
                    if before_callback is not None:
                        before_callback()
                    result.set_result(context.run(function, *args, **kwargs))
                except BaseException as exc:
                    result.set_exception(exc)
    finally:
        dispatcher.stopped.set()
        if worker.ident is not None:
            worker.join(timeout=1.0)
        _current.reset(token)
