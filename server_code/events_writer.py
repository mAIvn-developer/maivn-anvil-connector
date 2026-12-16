"""Coalescing event writer. Anvil-runtime-safe (no annotations)."""

import time

_CHUNK_KIND = "assistant_chunk"
_FLUSH_SECONDS = 0.1


class EventsWriter:
    """Persist drained UIEvents as ordered rows, coalescing assistant chunks."""

    def __init__(self, session_id, *, append, initial_seq=0):
        self._session_id = session_id
        self._append = append
        self._seq = initial_seq
        self._pending_text = []
        self._pending_payload = None
        self._deadline = None

    def flush_timeout(self):
        """Seconds until this batch is due, or None for a blocking queue read."""
        return None if self._deadline is None else max(0, self._deadline - time.monotonic())

    @property
    def seq(self):
        return self._seq

    def write(self, kind, payload):
        if kind == _CHUNK_KIND:
            data = payload.get("data") or {}
            if self._pending_payload is not None:
                previous = self._pending_payload.get("data") or {}
                old_source = self._pending_payload.get("source") or {}
                source = payload.get("source") or {}
                if (
                    data.get("replace_content")
                    or any(
                        previous.get(key) != data.get(key) for key in ("assistant_id", "message_id")
                    )
                    or any(
                        old_source.get(key) != source.get(key) for key in ("session_id", "actor")
                    )
                ):
                    self._flush_chunks()
            if self._pending_payload is None:
                self._deadline = time.monotonic() + _FLUSH_SECONDS
                self._pending_payload = dict(payload)
                self._pending_payload["data"] = dict(data)
                if payload.get("source"):
                    self._pending_payload["sources"] = []
            if payload.get("source"):
                self._pending_payload["sources"].append(dict(payload["source"]))
            self._pending_text.append(self._chunk_text(payload))
            if self.flush_timeout() == 0:
                self.flush()
            return
        self._flush_chunks()
        self._emit(kind, payload)

    def flush(self):
        self._flush_chunks()

    def _flush_chunks(self):
        if not self._pending_text or self._pending_payload is None:
            return
        text = "".join(self._pending_text)
        payload = self._pending_payload
        payload["data"]["text"] = text
        assistant = payload["data"].get("assistant")
        if isinstance(assistant, dict):
            payload["data"]["assistant"] = {**assistant, "delta": text}
        self._pending_text = []
        self._pending_payload = None
        self._deadline = None
        self._emit(_CHUNK_KIND, payload)

    def _emit(self, kind, payload):
        self._seq += 1
        self._append(seq=self._seq, kind=kind, payload=payload)

    @staticmethod
    def _chunk_text(payload):
        data = payload.get("data")
        if isinstance(data, dict):
            text = data.get("text")
            if isinstance(text, str):
                return text
        return ""
