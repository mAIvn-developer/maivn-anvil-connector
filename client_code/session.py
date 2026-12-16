# pyright: basic
"""Client-side session controller. Skulpt-safe (no annotations/typing).

Starts an agent run and drains its event stream behind a transport-agnostic
event API. ``call`` is injected (``anvil.server.call`` in production) so this
module has no direct server dependency.
"""

from .events import is_terminal, parse_row
from .poller import CadenceController

# Keep in sync with server_code/sessions.py, drain.py, interrupts.py, session_files.py.
_RPC_START = "maivn_start_session"
_RPC_DRAIN = "maivn_drain_events"
_RPC_SUBMIT_INTERRUPT = "maivn_submit_interrupt"
_RPC_CANCEL = "maivn_cancel_session"
_RPC_FILE = "maivn_session_file"
_DRAIN_RETRY_INTERVALS = (0.5, 1.0, 2.0)


class MaivnSession:
    """Starts a run and drains its event stream via an injected `call`."""

    def __init__(self, agent_key, call, cadence=None, example=None):
        self._agent_key = agent_key
        self._call = call
        # During model startup and short pauses, avoid a full second of extra
        # latency. Long silent waits (including approvals) still back off.
        self._cadence = cadence or CadenceController(warm=0.4)
        self._example = example
        self._handlers = {}
        self._source_handlers = {}
        self.session_id = None
        self._session_secret = None
        self._turn = 0
        self._polling_turn = None
        self._drain_failures = 0
        self.cursor = 0
        self.is_done = False
        self.next_interval = self._cadence.active

    def on(self, kind, handler):
        """Subscribe to a display kind, or ``*`` for every published packet."""
        self._handlers.setdefault(kind, []).append(handler)

    def on_source(self, source_type, handler):
        """Subscribe to an original SDK type, including child-agent events."""
        self._source_handlers.setdefault(source_type, []).append(handler)

    def start(self, messages):
        options = {"agent_key": self._agent_key, "messages": messages, "example": self._example}
        previous_id = self.session_id
        if previous_id is not None:
            options["session_id"] = previous_id
            options["session_secret"] = self._session_secret
        self._turn += 1
        self._drain_failures = 0
        try:
            result = self._call(_RPC_START, **options)
        except Exception:
            # A lost acknowledgement can leave a continuation running. Its
            # unread events must not be delivered to a later turn.
            self.detach()
            raise
        if isinstance(result, dict):
            self.session_id = result.get("session_id")
            self._session_secret = result.get("session_secret")
        else:
            self.session_id = result
            self._session_secret = None
        if self.session_id != previous_id:
            self.cursor = 0
        self.is_done = False
        self.next_interval = self._cadence.next_interval(got_events=True)

    def submit_interrupt(self, interrupt_id, response):
        self._call(
            _RPC_SUBMIT_INTERRUPT,
            session_id=self.session_id,
            session_secret=self._session_secret,
            interrupt_id=interrupt_id,
            response=response,
        )

    def owner(self):
        """The current server session, kept with a file so it can be fetched after later runs."""
        return (self.session_id, self._session_secret)

    def file(self, artifact_id, revision, download=False, owner=None):
        """Details of a file the run returned, plus the file itself when ``download``."""
        session_id, secret = owner or self.owner()
        return self._call(
            _RPC_FILE,
            session_id=session_id,
            session_secret=secret,
            artifact_id=artifact_id,
            revision=revision,
            download=bool(download),
        )

    def detach(self):
        """Discard an event stream and invalidate any drain still in flight."""
        self.session_id = None
        self._session_secret = None
        self.cursor = 0
        self._turn += 1
        self.is_done = True

    def cancel(self):
        session_id, secret = self.owner()
        # Detach before the RPC yields, including when the request fails.
        self.detach()
        if session_id is not None:
            return self._call(_RPC_CANCEL, session_id=session_id, session_secret=secret)
        return None

    def pump_once(self):
        turn = self._turn
        if self.is_done or self.session_id is None or self._polling_turn == turn:
            return self.next_interval
        self._polling_turn = turn
        try:
            return self._pump(turn)
        finally:
            if self._polling_turn == turn:
                self._polling_turn = None

    def recover_or_cancel(self):
        """Recover a finished turn, or return whether the failed turn was stopped."""
        turn = self._turn
        result = None
        try:
            result = self._call(
                _RPC_CANCEL,
                session_id=self.session_id,
                session_secret=self._session_secret,
                after_seq=self.cursor,
            )
            if turn != self._turn:
                return None
            if isinstance(result, dict) and result.get("finished") and result.get("rows"):
                self._consume(turn, result["rows"])
                return None
        except Exception:
            # The connection may still be down. Never attach a retry to this cursor.
            pass
        if turn != self._turn:
            return None
        self.detach()
        return isinstance(result, dict) and result.get("remote_cancelled") is True

    def _pump(self, turn):
        try:
            rows = (
                self._call(
                    _RPC_DRAIN,
                    session_id=self.session_id,
                    session_secret=self._session_secret,
                    after_seq=self.cursor,
                )
                or []
            )
        except Exception:
            if turn != self._turn:
                return self.next_interval
            if self._drain_failures >= len(_DRAIN_RETRY_INTERVALS):
                raise
            self.next_interval = _DRAIN_RETRY_INTERVALS[self._drain_failures]
            self._drain_failures += 1
            return self.next_interval
        if turn != self._turn:
            return self.next_interval
        return self._consume(turn, rows)

    def _consume(self, turn, rows):
        self._drain_failures = 0
        for row in rows:
            event = parse_row(row)
            if event.seq <= self.cursor:
                continue
            self.cursor = event.seq
            self._dispatch(event, turn)
            if turn != self._turn:
                return self.next_interval
            if is_terminal(event.kind) or event.kind in ("session_end", "cancelled"):
                self.is_done = True
                break
        self.next_interval = self._cadence.next_interval(got_events=bool(rows))
        return self.next_interval

    def _dispatch(self, event, turn):
        # A child's canonical 'final' is display kind 'agent_final'. It must
        # never trigger the root conversation's on('final') handler.
        for handlers in (
            self._handlers.get(event.kind, []),
            self._source_handlers.get(event.source_type, []),
            self._handlers.get("*", []),
        ):
            for handler in handlers:
                handler(event)
                if turn != self._turn:
                    return
