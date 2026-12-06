from fastapi import FastAPI

from app.database import Base, engine
from app.models.item import Item  # noqa: F401 - registers the model metadata

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Find-X",
    description="A trusted lost-and-found platform that helps reunite people with their belongings.",
    version="0.1.0",
)


@app.get("/", tags=["General"])
def home():
    return {
        "message": "Welcome to Find-X",
        "description": "Lost something? Found something? Let's reunite it with its owner.",
    }


@app.get("/health", tags=["General"])
def health_check():
    return {"status": "ok"}
