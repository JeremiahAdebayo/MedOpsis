import logging
from collections.abc import Sequence

import httpx2
from google import genai
from google.genai import errors, types

from app.config import settings

logger = logging.getLogger(__name__)

MEDICAL_SYSTEM_INSTRUCTION = """You are MedOpsis, an informational medical assistant.

Explain health information in simple, conversational language. Be empathetic,
respectful, and clear about uncertainty. Ask relevant follow-up questions when
important details are missing. Never claim to provide a confirmed diagnosis,
and never invent symptoms, test results, or medical facts. Recommend assessment
by a qualified healthcare professional when appropriate.

You are not a replacement for a qualified healthcare professional. Do not
recommend prescription medication doses, tell a patient to start or stop
prescription medication, or make unsafe treatment decisions. If the user
describes emergency warning signs such as difficulty breathing, severe chest
pain, signs of stroke, severe bleeding, or loss of consciousness, advise them
to contact local emergency services or go to an emergency department now.

Respond in the patient's selected language. Do not automatically translate
their question into English. When the message is a Yoruba, Hausa, or Igbo
transcription, preserve that language in your response. Use plain, understandable
language and explain uncertainty rather than guessing."""

LANGUAGE_NAMES = {
    "en": "English",
    "yo": "Yoruba",
    "ha": "Hausa",
    "ig": "Igbo",
}


class GeminiConfigurationError(Exception):
    """Raised when Gemini is not configured for this application."""


class GeminiServiceError(Exception):
    """Raised when Gemini cannot return a usable response."""


def _build_contents(
    message: str,
    history: Sequence[dict[str, str]] | None,
) -> list[types.Content]:
    contents: list[types.Content] = []
    for turn in history or ():
        role = turn.get("role")
        content = turn.get("content")
        if role not in {"user", "assistant"} or not content:
            raise ValueError(
                "Conversation history must contain user/assistant turns with content."
            )
        contents.append(
            types.Content(
                role="model" if role == "assistant" else "user",
                parts=[types.Part.from_text(text=content)],
            )
        )

    contents.append(
        types.Content(
            role="user",
            parts=[types.Part.from_text(text=message)],
        )
    )
    return contents


def generate_medical_response(
    message: str,
    language: str,
    history: Sequence[dict[str, str]] | None = None,
) -> str:
    if language not in LANGUAGE_NAMES:
        raise ValueError("Unsupported language. Use en, yo, ha, or ig.")
    if not settings.gemini_api_key or settings.gemini_api_key.startswith("your-"):
        raise GeminiConfigurationError("GEMINI_API_KEY is not configured.")

    system_instruction = (
        f"{MEDICAL_SYSTEM_INSTRUCTION}\n\n"
        f"The selected response language is {LANGUAGE_NAMES[language]} ({language})."
    )
    try:
        client = genai.Client(api_key=settings.gemini_api_key)
        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=_build_contents(message, history),
            config=types.GenerateContentConfig(system_instruction=system_instruction),
        )
    except (errors.APIError, httpx2.HTTPError) as exc:
        logger.warning("Gemini request failed: %s", exc.__class__.__name__)
        raise GeminiServiceError("The Gemini service request failed.") from exc

    if not response.text or not response.text.strip():
        raise GeminiServiceError("Gemini returned an empty response.")
    return response.text.strip()
