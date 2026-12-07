import pytest
from fastapi import HTTPException

from app import scanning


class FakeScanner:
    def __init__(self, result):
        self.result = result

    def ping(self):
        return "PONG"

    def instream(self, stream):
        assert stream.read() == b"test-file-bytes"
        return {"stream": self.result}


def test_local_development_can_skip_unconfigured_scanner(monkeypatch):
    monkeypatch.delenv("CLAMAV_HOST", raising=False)
    monkeypatch.setenv("REQUIRE_MALWARE_SCAN", "false")
    scanning.scan_upload(b"test-file-bytes")


def test_required_scanner_fails_closed_when_not_configured(monkeypatch):
    monkeypatch.delenv("CLAMAV_HOST", raising=False)
    monkeypatch.setenv("REQUIRE_MALWARE_SCAN", "true")
    with pytest.raises(HTTPException) as error:
        scanning.scan_upload(b"test-file-bytes")
    assert error.value.status_code == 503


def test_clean_file_is_accepted(monkeypatch):
    monkeypatch.setenv("CLAMAV_HOST", "clamav")
    monkeypatch.setenv("REQUIRE_MALWARE_SCAN", "true")
    monkeypatch.setattr(
        scanning.clamd,
        "ClamdNetworkSocket",
        lambda **kwargs: FakeScanner(("OK", None)),
    )
    scanning.scan_upload(b"test-file-bytes")


def test_detected_malware_is_rejected(monkeypatch):
    monkeypatch.setenv("CLAMAV_HOST", "clamav")
    monkeypatch.setenv("REQUIRE_MALWARE_SCAN", "true")
    monkeypatch.setattr(
        scanning.clamd,
        "ClamdNetworkSocket",
        lambda **kwargs: FakeScanner(("FOUND", "Eicar-Test-Signature")),
    )
    with pytest.raises(HTTPException) as error:
        scanning.scan_upload(b"test-file-bytes")
    assert error.value.status_code == 422


def test_scanner_connection_failure_rejects_upload(monkeypatch):
    monkeypatch.setenv("CLAMAV_HOST", "clamav")
    monkeypatch.setenv("REQUIRE_MALWARE_SCAN", "true")

    def unavailable(**kwargs):
        raise scanning.clamd.ConnectionError("scanner offline")

    monkeypatch.setattr(scanning.clamd, "ClamdNetworkSocket", unavailable)
    with pytest.raises(HTTPException) as error:
        scanning.scan_upload(b"test-file-bytes")
    assert error.value.status_code == 503


def test_unexpected_scanner_result_fails_closed(monkeypatch):
    monkeypatch.setenv("CLAMAV_HOST", "clamav")
    monkeypatch.setenv("REQUIRE_MALWARE_SCAN", "true")
    monkeypatch.setattr(
        scanning.clamd,
        "ClamdNetworkSocket",
        lambda **kwargs: FakeScanner(("ERROR", "scan limit exceeded")),
    )
    with pytest.raises(HTTPException) as error:
        scanning.scan_upload(b"test-file-bytes")
    assert error.value.status_code == 503
