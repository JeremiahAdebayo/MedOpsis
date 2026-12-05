from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.avatar import router as avatar_router
from app.api.chat import router as chat_router
from app.api.health import router as health_router
from app.api.voice import router as voice_router
from app.config import settings
from app.database.database import Base, engine, initialize_database
from app.models import ChatMessage, User
from app.services.auth import validate_secret_key


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    validate_secret_key()
    initialize_database()
    Base.metadata.create_all(bind=engine)
    try:
        yield
    finally:
        engine.dispose()


app = FastAPI(title="MedOpsis Backend", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_url],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router, prefix="/api")
app.include_router(auth_router, prefix="/api")
app.include_router(avatar_router, prefix="/api")
app.include_router(chat_router)
app.include_router(voice_router)