import pytest

from app import email_service


class FakeSMTP:
    def __init__(self, host, port, timeout):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.calls = []
        self.message = None

    def __enter__(self):
        self.calls.append(("enter",))
        return self

    def __exit__(self, exc_type, exc, traceback):
        self.calls.append(("exit", exc_type))

    def ehlo(self):
        self.calls.append(("ehlo",))

    def starttls(self):
        self.calls.append(("starttls",))

    def login(self, username, password):
        self.calls.append(("login", username, password))

    def send_message(self, message):
        self.message = message
        self.calls.append(("send_message",))


def test_email_is_configured_requires_host_and_sender(monkeypatch):
    monkeypatch.delenv("SMTP_HOST", raising=False)
    monkeypatch.delenv("SMTP_FROM_EMAIL", raising=False)
    assert email_service.email_is_configured() is False

    monkeypatch.setenv("SMTP_HOST", "smtp.example.test")
    assert email_service.email_is_configured() is False

    monkeypatch.setenv("SMTP_FROM_EMAIL", "noreply@example.test")
    assert email_service.email_is_configured() is True


def test_send_email_uses_starttls_authentication_and_message(monkeypatch):
    fake = FakeSMTP("smtp.example.test", 587, 15)
    monkeypatch.setenv("SMTP_HOST", "smtp.example.test")
    monkeypatch.setenv("SMTP_PORT", "587")
    monkeypatch.setenv("SMTP_USERNAME", "smtp-user")
    monkeypatch.setenv("SMTP_PASSWORD", "smtp-password")
    monkeypatch.setenv("SMTP_FROM_EMAIL", "noreply@example.test")
    monkeypatch.setenv("SMTP_USE_TLS", "true")
    monkeypatch.setattr(email_service.smtplib, "SMTP", lambda host, port, timeout: fake)

    email_service.send_email("member@example.test", "Verify your account", "Open the verification link.")

    assert fake.host == "smtp.example.test"
    assert fake.port == 587
    assert fake.timeout == 15
    assert fake.calls == [
        ("enter",),
        ("ehlo",),
        ("starttls",),
        ("ehlo",),
        ("login", "smtp-user", "smtp-password"),
        ("send_message",),
        ("exit", None),
    ]
    assert fake.message["From"] == "noreply@example.test"
    assert fake.message["To"] == "member@example.test"
    assert fake.message["Subject"] == "Verify your account"
    assert fake.message.get_content().strip() == "Open the verification link."


def test_send_email_can_use_provider_without_starttls_or_auth(monkeypatch):
    fake = FakeSMTP("localhost", 2525, 15)
    monkeypatch.setenv("SMTP_HOST", "localhost")
    monkeypatch.setenv("SMTP_PORT", "2525")
    monkeypatch.delenv("SMTP_USERNAME", raising=False)
    monkeypatch.delenv("SMTP_PASSWORD", raising=False)
    monkeypatch.setenv("SMTP_FROM_EMAIL", "noreply@example.test")
    monkeypatch.setenv("SMTP_USE_TLS", "false")
    monkeypatch.setattr(email_service.smtplib, "SMTP", lambda host, port, timeout: fake)

    email_service.send_email("member@example.test", "Notice", "A test message.")

    assert ("starttls",) not in fake.calls
    assert not any(call[0] == "login" for call in fake.calls)
    assert fake.message["To"] == "member@example.test"


@pytest.mark.parametrize(
    ("host", "sender"),
    [
        ("", "noreply@example.test"),
        ("smtp.example.test", ""),
    ],
)
def test_send_email_rejects_incomplete_configuration(monkeypatch, host, sender):
    monkeypatch.setenv("SMTP_HOST", host)
    monkeypatch.setenv("SMTP_FROM_EMAIL", sender)

    with pytest.raises(RuntimeError, match="Email delivery is not configured"):
        email_service.send_email("member@example.test", "Subject", "Body")
