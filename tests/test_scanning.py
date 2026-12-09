from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException

from app import scanning


def clamav_version(timestamp):
    return f"ClamAV 1.5.1/27891/{timestamp.strftime('%a %b %d %H:%M:%S %Y')}"


class FakeScanner:
    def __init__(self, result, version=None):
        self.result = result
        self.version_string = version or clamav_version(datetime.now(timezone.utc))

    def ping(self):
        return "PONG"

    def version(self):
        return self.version_string

    def instream(self, stream):
        assert stream.read() == b"test-file-bytes"
        return {"stream": self.result}


def test_signature_freshness_accepts_recent_database():
    now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
    result = scanning.signature_freshness(
        clamav_version(now - timedelta(hours=6)),
        now=now,
        max_age_hours=48,
    )
    assert result == {
        "status": "fresh",
        "database_version": "27891",
        "age_hours": 6.0,
        "max_age_hours": 48,
    }


def test_signature_freshness_marks_old_database_stale():
    now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
    result = scanning.signature_freshness(
        clamav_version(now - timedelta(hours=72)),
        now=now,
        max_age_hours=48,
    )
    assert result["status"] == "stale"
    assert result["age_hours"] == 72.0


def test_signature_freshness_marks_future_timestamp_unknown():
    now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)
    result = scanning.signature_freshness(
        clamav_version(now + timedelta(hours=1)),
        now=now,
        max_age_hours=48,
    )
    assert result["status"] == "unknown"


@pytest.mark.parametrize("version", ["", "ClamAV 1.5.1", "ClamAV 1.5.1/123/not-a-date"])
def test_signature_freshness_rejects_unparseable_version(version):
    with pytest.raises(ValueError):
        scanning.signature_freshness(version)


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


def test_clean_file_is_accepted_with_fresh_signatures(monkeypatch):
    monkeypatch.setenv("CLAMAV_HOST", "clamav")
    monkeypatch.setenv("REQUIRE_MALWARE_SCAN", "true")
    monkeypatch.setattr(
        scanning.clamd,
        "ClamdNetworkSocket",
        lambda **kwargs: FakeScanner(("OK", None)),
    )
    scanning.scan_upload(b"test-file-bytes")


def test_stale_signatures_reject_upload_before_scanning(monkeypatch):
    monkeypatch.setenv("CLAMAV_HOST", "clamav")
    monkeypatch.setenv("REQUIRE_MALWARE_SCAN", "true")
    stale = clamav_version(datetime.now(timezone.utc) - timedelta(days=4))
    scanner = FakeScanner(("OK", None), version=stale)
    monkeypatch.setattr(scanning.clamd, "ClamdNetworkSocket", lambda **kwargs: scanner)

    with pytest.raises(HTTPException) as error:
        scanning.scan_upload(b"test-file-bytes")
    assert error.value.status_code == 503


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
