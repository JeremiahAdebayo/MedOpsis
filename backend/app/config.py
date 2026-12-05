import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "")
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.6-flash")
    gemini_live_model: str = os.getenv(
        "GEMINI_LIVE_MODEL",
        "gemini-3.8-live",
    )
    yarngpt_api_key: str = os.getenv("YARNGPT_API_KEY", "")
    yarngpt_base_url: str = os.getenv(
        "YARNGPT_BASE_URL",
        "https://api.yarngpt.ai",
    ).rstrip("/")
    yarngpt_voice_yo: str = os.getenv("YARNGPT_VOICE_YO", "")
    yarngpt_voice_ha: str = os.getenv("YARNGPT_VOICE_HA", "")
    yarngpt_voice_ig: str = os.getenv("YARNGPT_VOICE_IG", "")
    secret_key: str = os.getenv("SECRET_KEY", "")
    database_url: str = os.getenv("DATABASE_URL", "sqlite:///./medopsis.db")
    frontend_url: str = os.getenv("FRONTEND_URL","http://localhost:5173").rstrip("/")
    livekit_url: str = os.getenv("LIVEKIT_URL", "").rstrip("/")
    livekit_api_key: str = os.getenv("LIVEKIT_API_KEY", "")
    livekit_api_secret: str = os.getenv("LIVEKIT_API_SECRET", "")


settings = Settings()
