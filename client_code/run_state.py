# pyright: basic
"""What one agent run produced, shared by the chat panel and the workflow run panel.

Skulpt-safe (no annotations/typing). Collects the files a run returned and the
private values it protected as events arrive, then builds the run details a
reply or result shows: duration, token counts and the privacy count.
"""

import json
import time


def new_run():
    return {"started": time.time(), "files": [], "private": 0}


def elapsed(run):
    return time.time() - run["started"] if run else 0


def track(run, event, session):
    """Record a returned file or a privacy count carried by ``event``."""
    if run is None:
        return
    data = event.data
    if event.kind == "artifact.available" and data.get("custody", "ordinary") == "ordinary":
        key = (data.get("artifact_id"), data.get("revision"))
        known = [(f["artifact_id"], f["revision"]) for f in run["files"]]
        if key[0] and key not in known:
            run["files"].append(
                {"artifact_id": key[0], "revision": key[1], "owner": session.owner()}
            )
    enrichment = data.get("enrichment") if isinstance(data.get("enrichment"), dict) else data
    redaction = enrichment.get("redaction") if isinstance(enrichment, dict) else None
    if isinstance(redaction, dict):
        count = redaction.get("count") or redaction.get("masked") or 0
        if isinstance(count, int) and not isinstance(count, bool):
            run["private"] = max(run["private"], count)
    if isinstance(data.get("private_values"), int):
        run["private"] = max(run["private"], data["private_values"])


def details(run, event):
    """Duration (reported, or measured here), token counts and the privacy count."""
    data = event.data
    run = run or new_run()
    result = {"duration_ms": data.get("duration_ms")}
    if result["duration_ms"] is None:
        result["duration_ms"] = int(elapsed(run) * 1000)
    if isinstance(data.get("token_usage"), dict):
        result["token_usage"] = data["token_usage"]
    if run["private"]:
        result["private_values"] = run["private"]
    return result


def describe_files(run, session):
    """Name, type and size of each returned file; downloads fetch the bytes later."""
    described = []
    for item in (run or {}).get("files", []):
        entry = dict(item)
        try:
            info = session.file(item["artifact_id"], item["revision"], owner=item["owner"])
            entry.update({k: info.get(k) for k in ("filename", "mime_type", "size_bytes")})
        except Exception:
            entry.setdefault("filename", "File")
        described.append(entry)
    return described


def download(session, file):
    """Download a returned file; the server checks it against its published details."""
    import anvil.media

    result = session.file(
        file["artifact_id"], file["revision"], download=True, owner=file.get("owner")
    )
    anvil.media.download(result["file"])


def _plain(value):
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def readable_answer(spec, value):
    """The answer as the person chose it: option labels, not values or JSON."""
    labels = {str(o.get("value")): str(o.get("label")) for o in spec.get("options") or []}
    try:
        parsed = json.loads(value) if value[:1] in ("[", "{") else value
    except ValueError:
        parsed = value
    if isinstance(parsed, list):
        return ", ".join(labels.get(str(item), str(item)) for item in parsed)
    if isinstance(parsed, dict):
        return " · ".join(str(k) + ": " + _plain(v) for k, v in parsed.items())
    if spec.get("control") == "boolean":
        return "Yes" if str(value) == "yes" else "No"
    return labels.get(str(value), str(value))


def start_failure(exc):
    """``(message, next step)`` for a run that could not start.

    The server raises its explained refusals (an agent that is not available here, a
    usage limit) as Anvil wrapped errors, whose text is written for people. Anything
    else is shown as a connection problem, never as raw error text.
    """
    import anvil.server

    wrapped = getattr(anvil.server, "AnvilWrappedError", None)
    if wrapped is not None and isinstance(exc, wrapped) and str(exc).strip():
        return str(exc).strip(), ""
    return "Could not start the agent.", "Check the connection, then try again."
