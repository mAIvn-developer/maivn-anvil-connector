"""Files an agent returned in a run: their details, and their verified bytes.

Anvil-runtime-safe (no annotations). The browser may only ask about a file its
own session's run announced (an ``artifact.available`` event in that session),
and only ordinary files; vault-private files keep their separate workflow.
"""

import anvil.server

from . import sessions, tables

RPC_FILE = "maivn_session_file"


def _announced(session_id, artifact_id, revision):
    for row in tables.app_tables.maivn_events.search(
        session_id=session_id, kind="artifact.available"
    ):
        data = (row["payload"] or {}).get("data") or {}
        if (
            data.get("artifact_id") == artifact_id
            and data.get("revision") == revision
            and data.get("custody", "ordinary") == "ordinary"
        ):
            return True
    return False


@anvil.server.callable(RPC_FILE)
def session_file(*, session_id, session_secret, artifact_id, revision, download=False):
    """Return ``{"filename", "mime_type", "size_bytes"}``, plus ``"file"`` when downloading."""
    sessions.authorize(session_id, session_secret)
    if not isinstance(artifact_id, str) or not isinstance(revision, int):
        raise ValueError("Unknown file")
    if not _announced(session_id, artifact_id, revision):
        raise ValueError("Unknown file")
    from .gateway import get_client

    client = get_client()
    metadata = client.artifacts.get(artifact_id, revision=revision)
    details = {
        "filename": metadata.display_filename,
        "mime_type": metadata.mime_type,
        "size_bytes": metadata.byte_size,
    }
    if download:
        fetched = client.artifacts.download(artifact_id, revision=revision)
        if fetched.sha256 != metadata.sha256 or fetched.size_bytes != metadata.byte_size:
            raise ValueError("The file did not match its published details")
        import anvil

        details["file"] = anvil.BlobMedia(
            content_type=fetched.mime_type, content=fetched.content, name=fetched.filename
        )
    return details
