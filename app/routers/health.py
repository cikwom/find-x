"""Liveness and dependency readiness checks for orchestration and monitoring."""
import os

import clamd
from fastapi import APIRouter, HTTPException
from redis import Redis
from sqlalchemy import text

from app.database import engine
from app.email_service import email_is_configured
from app.scanning import scanner_signature_freshness
from app.storage import storage_backend

router = APIRouter(tags=["Health"])


@router.get("/health")
def liveness():
    return {"status": "ok"}


@router.get("/health/ready")
def readiness():
    checks = {
        "database": "ok",
        "redis": "skipped",
        "malware_scanner": "skipped",
        "malware_signatures": "skipped",
        "email_delivery": "skipped",
    }
    signature_details = None
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
    except Exception:
        checks["database"] = "unavailable"

    redis_uri = os.getenv("RATE_LIMIT_STORAGE_URI", "").strip()
    if redis_uri and not redis_uri.startswith("memory://"):
        try:
            Redis.from_url(redis_uri, socket_connect_timeout=2, socket_timeout=2).ping()
            checks["redis"] = "ok"
        except Exception:
            checks["redis"] = "unavailable"

    scanner_host = os.getenv("CLAMAV_HOST", "").strip()
    scanner_required = os.getenv("REQUIRE_MALWARE_SCAN", "false").lower() in {"1", "true", "yes"}
    if scanner_host:
        try:
            scanner = clamd.ClamdNetworkSocket(
                host=scanner_host,
                port=int(os.getenv("CLAMAV_PORT", "3310")),
                timeout=2,
            )
            if scanner.ping() != "PONG":
                checks["malware_scanner"] = "unavailable"
                checks["malware_signatures"] = "unknown"
            else:
                checks["malware_scanner"] = "ok"
                try:
                    signature_details = scanner_signature_freshness(scanner)
                    checks["malware_signatures"] = signature_details["status"]
                except Exception:
                    checks["malware_signatures"] = "unknown"
        except Exception:
            checks["malware_scanner"] = "unavailable"
            checks["malware_signatures"] = "unknown"
    elif scanner_required:
        checks["malware_scanner"] = "unavailable"
        checks["malware_signatures"] = "unknown"

    email_required = os.getenv("REQUIRE_EMAIL_VERIFICATION", "false").lower() in {"1", "true", "yes"}
    if email_required:
        checks["email_delivery"] = "configured" if email_is_configured() else "unavailable"

    checks["file_storage"] = storage_backend()
    if signature_details:
        checks["malware_signature_age_hours"] = signature_details["age_hours"]
        checks["malware_signature_version"] = signature_details["database_version"]
        checks["malware_signature_max_age_hours"] = signature_details["max_age_hours"]

    required = ["database"]
    if redis_uri and not redis_uri.startswith("memory://"):
        required.append("redis")
    if scanner_required:
        required.extend(["malware_scanner", "malware_signatures"])
    if email_required:
        required.append("email_delivery")
    if any(checks[name] in {"unavailable", "stale", "unknown"} for name in required):
        raise HTTPException(status_code=503, detail={"status": "not_ready", "checks": checks})
    return {"status": "ready", "checks": checks}
