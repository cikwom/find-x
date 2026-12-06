from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.database import Base, engine
from app.models import (  # noqa: F401 - register model metadata
    AbuseReport, AuditLog, Claim, Conversation, ConversationMessage, Item, ItemMedia,
    Notification, Reunion, User,
)
from app.routers.admin import router as admin_router
from app.routers.auth import router as auth_router
from app.routers.claims import router as claims_router
from app.routers.conversations import router as conversations_router
from app.routers.items import router as items_router
from app.routers.media import router as media_router, UPLOAD_DIR
from app.routers.notifications import router as notifications_router
from app.routers.reports import router as reports_router
from app.routers.reunions import router as reunions_router

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Find-X",
    description="A trusted lost-and-found platform that helps reunite people with their belongings.",
    version="0.8.0",
)

app.include_router(auth_router)
app.include_router(items_router)
app.include_router(media_router)
app.include_router(claims_router)
app.include_router(conversations_router)
app.include_router(notifications_router)
app.include_router(reunions_router)
app.include_router(reports_router)
app.include_router(admin_router)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")


@app.get("/", tags=["General"])
def home():
    return {
        "message": "Welcome to Find-X",
        "description": "Lost something? Found something? Let's reunite it with its owner.",
    }


@app.get("/health", tags=["General"])
def health_check():
    return {"status": "ok"}
