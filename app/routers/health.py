"""Liveness and dependency readiness checks for orchestration and monitoring."""
import os

import clamd
from fastapi import APIRouter, HTTPException
from redis import Redis
from sqlalchemy import text

from app.database import engine
from app.email_service import email_is_configured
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
        "email_delivery": "skipped",
    }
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
            checks["malware_scanner"] = "ok" if scanner.ping() == "PONG" else "unavailable"
        except Exception:
            checks["malware_scanner"] = "unavailable"
    elif scanner_required:
        checks["malware_scanner"] = "unavailable"

    email_required = os.getenv("REQUIRE_EMAIL_VERIFICATION", "false").lower() in {"1", "true", "yes"}
    if email_required:
        checks["email_delivery"] = "configured" if email_is_configured() else "unavailable"

    checks["file_storage"] = storage_backend()
    required = ["database"]
    if redis_uri and not redis_uri.startswith("memory://"):
        required.append("redis")
    if scanner_required:
        required.append("malware_scanner")
    if email_required:
        required.append("email_delivery")
    if any(checks[name] == "unavailable" for name in required):
        raise HTTPException(status_code=503, detail={"status": "not_ready", "checks": checks})
    return {"status": "ready", "checks": checks}
