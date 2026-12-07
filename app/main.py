import os

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.limiter import limiter
from app.models import (  # noqa: F401 - register model metadata
    AbuseReport, AuditLog, Claim, ClaimEvidence, Conversation, ConversationMessage, EmailActionToken,
    Item, ItemMedia, Notification, Reunion, User,
)
from app.routers.admin import router as admin_router
from app.routers.auth import router as auth_router
from app.routers.claim_evidence import router as claim_evidence_router
from app.routers.claims import router as claims_router
from app.routers.conversations import router as conversations_router
from app.routers.health import router as health_router
from app.routers.items import router as items_router
from app.routers.media import router as media_router
from app.routers.legacy_media import router as legacy_media_router
from app.routers.notifications import router as notifications_router
from app.routers.reports import router as reports_router
from app.routers.reunions import router as reunions_router

app = FastAPI(
    title="Find-X",
    description="A trusted lost-and-found platform that helps reunite people with their belongings.",
    version="0.15.0",
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(SlowAPIMiddleware)

allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "FRONTEND_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    ).split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

app.include_router(health_router)
app.include_router(auth_router)
app.include_router(items_router)
app.include_router(media_router)
app.include_router(legacy_media_router)
app.include_router(claims_router)
app.include_router(claim_evidence_router)
app.include_router(conversations_router)
app.include_router(notifications_router)
app.include_router(reports_router)
app.include_router(reunions_router)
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
