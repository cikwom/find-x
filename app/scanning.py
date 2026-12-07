"""Fail-closed malware scanning for user-uploaded files."""

import io
import os

import clamd
from fastapi import HTTPException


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
        result = scanner.instream(io.BytesIO(data))
        scan_status, signature = result.get("stream", ("ERROR", "Missing scan result"))
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail="The malware scanner is unavailable; the upload was rejected.",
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
