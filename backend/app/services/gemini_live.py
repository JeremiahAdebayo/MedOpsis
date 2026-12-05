import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx2
from google import genai
from google.genai import errors, types
from websockets.exceptions import InvalidStatus

from app.config import settings
from app.services.gemini import MEDICAL_SYSTEM_INSTRUCTION

logger = logging.getLogger(__name__)
INPUT_AUDIO_MIME_TYPE = "audio/pcm;rate=16000"
OUTPUT_SAMPLE_RATE = 24000

VOICE_SYSTEM_INSTRUCTION = (
    f"{MEDICAL_SYSTEM_INSTRUCTION}\n\n"
    "For this voice session, the patient has selected English. Respond in "
    "clear, simple, conversational English that is easy to understand when "
    "spoken aloud. Follow the same medical safety guidance above."
)


class GeminiLiveConfigurationError(Exception):
    """Raised when Gemini Live is not configured for this application."""


class GeminiLiveServiceError(Exception):
    """Raised when a Gemini Live session cannot be established or maintained."""


def build_live_config() -> types.LiveConnectConfig:
    return types.LiveConnectConfig(
        response_modalities=["AUDIO"],
        system_instruction=VOICE_SYSTEM_INSTRUCTION,
        speech_config=types.SpeechConfig(language_code="en-US"),
        input_audio_transcription=types.AudioTranscriptionConfig(),
        output_audio_transcription=types.AudioTranscriptionConfig(),
    )


@asynccontextmanager
async def connect_gemini_live_session() -> AsyncIterator[genai.live.AsyncSession]:
    if not settings.gemini_api_key or settings.gemini_api_key.startswith("your-"):
        raise GeminiLiveConfigurationError("GEMINI_API_KEY is not configured.")

    client = genai.Client(
        api_key=settings.gemini_api_key,
        http_options={"api_version": "v1beta"},
    )
    try:
        async with client.aio.live.connect(
            model=settings.gemini_live_model,
            config=build_live_config(),
        ) as session:
            yield session
    except (
        errors.APIError,
        httpx2.HTTPError,
        InvalidStatus,
        TimeoutError,
        ConnectionError,
    ) as exc:
        logger.warning("Gemini Live request failed: %s", exc.__class__.__name__)
        raise GeminiLiveServiceError(
            "The Gemini Live service is temporarily unavailable."
        ) from exc
    finally:
        await client.aio.aclose()
