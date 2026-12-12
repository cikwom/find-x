import os

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.limiter import limiter
from app.models import (  # noqa: F401 - register model metadata
    AbuseReport, AuditLog, Claim, ClaimEvidence, Conversation, ConversationMessage, EmailActionToken,
    Item, ItemMedia, Notification, Reunion, SuccessStory, User, ParticipantIdentityDocument,
)
from app.routers.admin import router as admin_router
from app.routers.auth import router as auth_router
from app.routers.claim_evidence import router as claim_evidence_router
from app.routers.claims import router as claims_router
from app.routers.conversations import router as conversations_router
from app.routers.health import router as health_router
from app.routers.items import router as items_router
from app.routers.identity_documents import router as identity_documents_router
from app.routers.media import router as media_router
from app.routers.legacy_media import router as legacy_media_router
from app.routers.notifications import router as notifications_router
from app.routers.reports import router as reports_router
from app.routers.reunions import router as reunions_router
from app.routers.success_stories import router as success_stories_router

from app.security import APP_ENV


def parse_frontend_origins(raw_origins: str, app_env: str) -> list[str]:
    origins = [origin.strip() for origin in raw_origins.split(",") if origin.strip()]
    if app_env in {"production", "prod"} and "*" in origins:
        raise RuntimeError("Wildcard CORS origins are not allowed in production.")
    return origins


app = FastAPI(
    title="Find-X",
    description="A trusted lost-and-found platform that helps reunite people with their belongings.",
    version="0.15.0",
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

allowed_origins = parse_frontend_origins(
    os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ),
    APP_ENV,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy",
        "camera=(self), microphone=(), geolocation=(self)",
    )
    if request.url.scheme == "https":
        response.headers.setdefault(
            "Strict-Transport-Security",
            "max-age=31536000; includeSubDomains",
        )
    return response


app.include_router(health_router)
app.include_router(auth_router)
app.include_router(items_router)
app.include_router(media_router)
app.include_router(legacy_media_router)
app.include_router(claims_router)
app.include_router(claim_evidence_router)
app.include_router(identity_documents_router)
app.include_router(conversations_router)
app.include_router(notifications_router)
app.include_router(reports_router)
app.include_router(reunions_router)
app.include_router(success_stories_router)
app.include_router(admin_router)


@app.get("/", tags=["General"])
def home():
    return {
        "message": "Welcome to Find-X",
        "description": "Lost something? Found something? Let's reunite it with its owner.",
    }


@app.get("/health", tags=["General"])
def health_check():
    return {"status": "ok"}
