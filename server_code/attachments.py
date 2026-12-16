"""Media attachment helpers. Anvil-runtime-safe (no annotations)."""

import base64
import hashlib


def media_to_attachment(media):
    """Convert an Anvil Media object into a v2 owned Attachment payload.

    The result plugs directly into ``HumanMessage(attachments=[...])``. PDFs and
    images are carried as inline base64 so the platform receives them natively.
    """
    data = media.get_bytes()
    content_hash = hashlib.sha256(data).hexdigest()
    return {
        "attachment_id": "att-" + content_hash[:16],
        "filename": media.name or "attachment",
        "mime_type": media.get_content_type(),
        "size_bytes": len(data),
        "inline_base64": base64.b64encode(data).decode("ascii"),
        "content_hash": content_hash,
    }


def media_list_to_attachments(items):
    return [media_to_attachment(m) for m in items]
