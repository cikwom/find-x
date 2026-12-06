from fastapi import FastAPI

from app.database import Base, engine
from app.models.item import Item  # noqa: F401 - registers model metadata
from app.routers.items import router as items_router

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Find-X",
    description="A trusted lost-and-found platform that helps reunite people with their belongings.",
    version="0.2.0",
)

app.include_router(items_router)


@app.get("/", tags=["General"])
def home():
    return {
        "message": "Welcome to Find-X",
        "description": "Lost something? Found something? Let's reunite it with its owner.",
    }


@app.get("/health", tags=["General"])
def health_check():
    return {"status": "ok"}
