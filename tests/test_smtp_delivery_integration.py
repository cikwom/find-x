import os
import time
from uuid import uuid4

import httpx
import pytest

from app.email_service import send_email


MAILPIT_API_URL = os.getenv("MAILPIT_API_URL")
pytestmark = pytest.mark.skipif(
    not MAILPIT_API_URL,
    reason="MAILPIT_API_URL is configured only in SMTP integration CI",
)


def test_send_email_delivers_message_to_smtp_server(monkeypatch):
    subject = f"Find-X SMTP integration {uuid4().hex}"
    body = "This message travelled through the SMTP transport to the test mailbox."
    recipient = f"recipient-{uuid4().hex[:10]}@findx.test"

    monkeypatch.setenv("SMTP_HOST", os.getenv("SMTP_HOST", "localhost"))
    monkeypatch.setenv("SMTP_PORT", os.getenv("SMTP_PORT", "1025"))
    monkeypatch.setenv("SMTP_FROM_EMAIL", "noreply@findx.test")
    monkeypatch.setenv("SMTP_USE_TLS", "false")
    monkeypatch.delenv("SMTP_USERNAME", raising=False)
    monkeypatch.delenv("SMTP_PASSWORD", raising=False)

    send_email(recipient, subject, body)

    # Mailpit exposes the received message over its HTTP API. Retry briefly
    # because SMTP acceptance and mailbox indexing are asynchronous.
    deadline = time.monotonic() + 10
    received = None
    while time.monotonic() < deadline:
        response = httpx.get(f"{MAILPIT_API_URL}/api/v1/messages", timeout=2)
        response.raise_for_status()
        messages = response.json().get("messages", [])
        received = next(
            (message for message in messages if message.get("Subject") == subject),
            None,
        )
        if received:
            break
        time.sleep(0.25)

    assert received is not None, "SMTP message was not visible in the Mailpit inbox"
    detail_response = httpx.get(
        f"{MAILPIT_API_URL}/api/v1/message/{received['ID']}",
        timeout=2,
    )
    detail_response.raise_for_status()
    detail = detail_response.json()

    assert detail["Subject"] == subject
    assert body in detail.get("Text", "")
    assert recipient in str(detail.get("To", ""))
    assert "noreply@findx.test" in str(detail.get("From", ""))
