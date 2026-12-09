"""Fail-closed malware scanning and signature-database freshness checks."""

import io
import os
from datetime import datetime, timezone

import clamd
from fastapi import HTTPException


def signature_freshness(
    version_string: str,
    *,
    now: datetime | None = None,
    max_age_hours: float | None = None,
) -> dict:
    """Parse ClamAV VERSION output and classify the signature database age."""
    parts = version_string.split("/", 2)
    if len(parts) != 3 or not parts[1].strip():
        raise ValueError("ClamAV returned an unrecognised VERSION response.")

    try:
        database_date = datetime.strptime(
            parts[2].strip(), "%a %b %d %H:%M:%S %Y"
        ).replace(tzinfo=timezone.utc)
    except ValueError as exc:
        raise ValueError("ClamAV signature database timestamp is unrecognised.") from exc

    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)
    current_time = current_time.astimezone(timezone.utc)

    allowed_age = (
        max_age_hours
        if max_age_hours is not None
        else float(os.getenv("CLAMAV_MAX_SIGNATURE_AGE_HOURS", "48"))
    )
    if allowed_age <= 0:
        raise ValueError("CLAMAV_MAX_SIGNATURE_AGE_HOURS must be greater than zero.")

    age_hours = (current_time - database_date).total_seconds() / 3600
    if age_hours < 0:
        status = "unknown"
    elif age_hours > allowed_age:
        status = "stale"
    else:
        status = "fresh"

    return {
        "status": status,
        "database_version": parts[1].strip(),
        "age_hours": round(age_hours, 2),
        "max_age_hours": allowed_age,
    }


def scanner_signature_freshness(scanner, *, now: datetime | None = None) -> dict:
    """Read and classify the signature database reported by clamd."""
    return signature_freshness(scanner.version(), now=now)


def scan_upload(data: bytes) -> None:
    host = os.getenv("CLAMAV_HOST", "").strip()
    required = os.getenv("REQUIRE_MALWARE_SCAN", "false").lower() in {"1", "true", "yes"}
    if not host:
        if required:
            raise HTTPException(
                status_code=503,
                detail="File scanning is required but the malware scanner is not configured.",
            )
        return

    try:
        scanner = clamd.ClamdNetworkSocket(
            host=host,
            port=int(os.getenv("CLAMAV_PORT", "3310")),
            timeout=float(os.getenv("CLAMAV_TIMEOUT_SECONDS", "45")),
        )
        if scanner.ping() != "PONG":
            raise RuntimeError("Malware scanner did not respond to PING.")
        signature_status = scanner_signature_freshness(scanner)
        if signature_status["status"] != "fresh":
            raise RuntimeError("Malware signature database is stale or its age is unknown.")
        result = scanner.instream(io.BytesIO(data))
        scan_status, signature = result.get("stream", ("ERROR", "Missing scan result"))
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="The malware scanner is unavailable or its signatures are stale; the upload was rejected.",
        ) from exc

    if scan_status == "FOUND":
        raise HTTPException(
            status_code=422,
            detail="The uploaded file was rejected because malware was detected.",
        )
    if scan_status != "OK":
        raise HTTPException(
            status_code=503,
            detail="The malware scanner could not verify this file; the upload was rejected.",
        )
