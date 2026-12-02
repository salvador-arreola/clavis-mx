"""Resend client. Never logs the API key, recipients or message bodies."""
import base64
import logging
import os

import httpx

log = logging.getLogger(__name__)
BASE = "https://api.resend.com"


class MailError(Exception):
    def __init__(self, status: int | None, name: str | None = None):
        super().__init__(f"resend error: {status} {name}")
        self.status, self.name = status, name


def send(*, to: str, subject: str, html: str, text: str, attachments: list[tuple[str, bytes]], key: str) -> str:
    """Send one message. `key` makes a retry within 24 hours return the first result instead of sending again."""
    api_key = os.getenv("RESEND_API_KEY")
    if not api_key:
        log.error("RESEND_API_KEY is not set")
        raise MailError(401, "not_configured")
    body = {
        "from": os.getenv("MAIL_FROM", "Clavis <facturas@clavis.mx>"),
        "to": [to], "subject": subject, "html": html, "text": text,
        "attachments": [{"filename": name, "content": base64.b64encode(data).decode()} for name, data in attachments],
    }
    try:
        res = httpx.post(os.getenv("RESEND_BASE_URL", BASE) + "/emails", json=body, timeout=30, headers={
            "Authorization": f"Bearer {api_key}", "Idempotency-Key": key[:256]})
    except httpx.HTTPError as e:
        log.warning("resend failed: %s", type(e).__name__)
        raise MailError(None) from e
    if res.is_error:
        try:
            name = res.json().get("name")
        except ValueError:
            name = None
        log.warning("resend returned %s %s", res.status_code, name)
        raise MailError(res.status_code, name)
    return res.json().get("id", "")
