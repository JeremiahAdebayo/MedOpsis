import asyncio
import json
import logging
import re
import time
from collections.abc import AsyncGenerator, AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

import httpx2
import websockets
from websockets.exceptions import InvalidStatus, WebSocketException

from app.config import settings

logger = logging.getLogger(__name__)

ASR_PATH = "/api/v1/asr/stream"
TTS_PATH = "/api/v1/streaming/conversation"
ASR_MAX_MESSAGE_BYTES = 65_536
ASR_PLAYBACK_CHUNK_BYTES = 8_000
ASR_BYTES_PER_SECOND = 16_000 * 2
TTS_MAX_TEXT_CHARACTERS = 5_000
TTS_STREAM_CHUNK_BYTES = 32_768


class YarnGPTConfigurationError(Exception):
    """Raised when YarnGPT is not configured."""


class YarnGPTServiceError(Exception):
    """Raised when YarnGPT cannot process a voice request."""


@dataclass(frozen=True)
class ASRLimits:
    max_message_bytes: int = ASR_MAX_MESSAGE_BYTES
    max_audio_speed: float = 2.0


def is_configured() -> bool:
    return bool(settings.yarngpt_api_key and not settings.yarngpt_api_key.startswith("your-"))


def _require_api_key() -> str:
    if not is_configured():
        raise YarnGPTConfigurationError("YARNGPT_API_KEY is not configured.")
    return settings.yarngpt_api_key


def asr_websocket_url() -> str:
    parsed = urlsplit(settings.yarngpt_base_url)
    scheme = {"https": "wss", "http": "ws"}.get(parsed.scheme)
    if scheme is None or not parsed.netloc:
        raise YarnGPTConfigurationError("YARNGPT_BASE_URL must use HTTP or HTTPS.")
    path = f"{parsed.path.rstrip('/')}{ASR_PATH}"
    return urlunsplit((scheme, parsed.netloc, path, "", ""))


def _safe_provider_message(status_code: int | None, code: str = "") -> str:
    normalized_code = code.upper()
    if status_code == 401 or normalized_code in {"INVALID_API_KEY", "UNAUTHORIZED"}:
        return "YarnGPT authentication failed. Check the server configuration."
    if normalized_code == "QUOTA_EXCEEDED":
        return "YarnGPT has insufficient credits to process this request."
    if normalized_code == "SUBSCRIPTION_INACTIVE":
        return "YarnGPT subscription is inactive. Check the provider account."
    if normalized_code == "SPENDING_LIMIT_REACHED":
        return "YarnGPT account spending limit was reached."
    if normalized_code == "RATE_LIMITED" or status_code == 429:
        return "YarnGPT is rate limited. Please try again shortly."
    if normalized_code == "TEXT_TOO_LONG":
        return "The medical response exceeds YarnGPT's speech synthesis limits."
    if normalized_code == "VOICE_NOT_FOUND":
        return "The configured YarnGPT voice is unavailable. Use the provider default."
    if status_code == 402:
        return "YarnGPT account access is limited. Check its subscription and spending limits."
    if normalized_code == "PRODUCT_NOT_ENABLED" or status_code == 403:
        return "The required YarnGPT voice feature is not enabled for this account."
    if normalized_code in {
        "INVALID_INPUT",
        "INVALID_LANGUAGE_PAIR",
        "UNSUPPORTED_FORMAT",
    }:
        return "YarnGPT rejected the voice request configuration."
    return "YarnGPT is temporarily unavailable. Please try again."


def _provider_error_message(message: dict[str, object]) -> str:
    error = message.get("error")
    code = ""
    if isinstance(error, dict):
        code = str(error.get("code", ""))
    elif isinstance(error, str):
        code = error
    status_code = message.get("status_code")
    if isinstance(status_code, int):
        return _safe_provider_message(status_code, code)
    return _safe_provider_message(None, code)


def parse_asr_message(raw_message: str | bytes) -> dict[str, object]:
    try:
        if isinstance(raw_message, bytes):
            raw_message = raw_message.decode("utf-8")
        message = json.loads(raw_message)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise YarnGPTServiceError("YarnGPT returned an invalid ASR message.") from exc
    if not isinstance(message, dict):
        raise YarnGPTServiceError("YarnGPT returned an invalid ASR message.")
    if message.get("type") == "error":
        raise YarnGPTServiceError(_provider_error_message(message))
    return message


def build_asr_start_message() -> str:
    return json.dumps(
        {
            "type": "start",
            "audio": {
                "encoding": "pcm_s16le",
                "sample_rate": 16000,
                "channels": 1,
            },
            "options": {"partials": True},
        }
    )


def parse_asr_limits(started_message: dict[str, object]) -> ASRLimits:
    raw_limits = started_message.get("limits")
    if not isinstance(raw_limits, dict):
        return ASRLimits()

    def limit_value(keys: tuple[str, ...], default: int | float) -> int | float:
        for key in keys:
            value = raw_limits.get(key)
            if isinstance(value, bool):
                continue
            if isinstance(value, (int, float)) and value > 0:
                return value
        return default

    max_message_bytes = int(
        limit_value(
            (
                "max_message_bytes",
                "max_audio_message_bytes",
                "audio_message_bytes",
                "max_bytes_per_message",
            ),
            ASR_MAX_MESSAGE_BYTES,
        )
    )
    max_audio_speed = float(
        limit_value(
            (
                "max_audio_speed",
                "max_audio_speed_multiplier",
                "audio_speed_multiplier",
                "max_speed",
            ),
            2.0,
        )
    )
    max_message_bytes = min(max_message_bytes, ASR_MAX_MESSAGE_BYTES)
    if max_message_bytes < 2:
        raise YarnGPTServiceError("YarnGPT returned invalid ASR stream limits.")
    return ASRLimits(
        max_message_bytes=max_message_bytes,
        max_audio_speed=max_audio_speed,
    )


@asynccontextmanager
async def connect_asr() -> AsyncGenerator[websockets.ClientConnection, None]:
    api_key = _require_api_key()
    try:
        async with websockets.connect(
            asr_websocket_url(),
            additional_headers={"Authorization": f"Bearer {api_key}"},
            max_size=ASR_MAX_MESSAGE_BYTES,
            open_timeout=10,
        ) as connection:
            yield connection
    except InvalidStatus as exc:
        status_code = getattr(exc.response, "status_code", None)
        logger.warning("YarnGPT ASR handshake failed with status %s", status_code)
        raise YarnGPTServiceError(_safe_provider_message(status_code)) from exc
    except (WebSocketException, OSError, TimeoutError) as exc:
        logger.warning("YarnGPT ASR connection failed: %s", exc.__class__.__name__)
        raise YarnGPTServiceError(
            "YarnGPT speech recognition is temporarily unavailable."
        ) from exc


class AudioPacer:
    def __init__(self, limits: ASRLimits | None = None) -> None:
        self.limits = limits or ASRLimits()
        self.started_at = time.monotonic()
        self.sent_bytes = 0
        self.chunk_size = min(
            ASR_PLAYBACK_CHUNK_BYTES,
            self.limits.max_message_bytes & ~1,
        )
        self.bytes_per_second = ASR_BYTES_PER_SECOND * min(
            1.0,
            self.limits.max_audio_speed,
        )

    async def send(
        self,
        connection: websockets.ClientConnection,
        audio: bytes,
    ) -> None:
        if len(audio) % 2:
            raise YarnGPTServiceError(
                "Audio chunks must contain complete 16-bit PCM samples."
            )
        for offset in range(0, len(audio), self.chunk_size):
            chunk = audio[offset : offset + self.chunk_size]
            deadline = self.started_at + self.sent_bytes / self.bytes_per_second
            delay = max(0.0, deadline - time.monotonic())
            if delay:
                await asyncio.sleep(delay)
            await connection.send(chunk)
            self.sent_bytes += len(chunk)


def _tts_payload(text: str, language: str) -> dict[str, str]:
    if len(text) > TTS_MAX_TEXT_CHARACTERS:
        raise YarnGPTServiceError(
            "The medical response exceeds YarnGPT's 5,000-character speech limit."
        )
    payload = {"text": text, "output_format": "pcm"}
    configured_voice = {
        "yo": settings.yarngpt_voice_yo,
        "ha": settings.yarngpt_voice_ha,
        "ig": settings.yarngpt_voice_ig,
    }.get(language, "")
    if configured_voice.strip():
        payload["voice"] = configured_voice.strip()
    return payload


def _parse_pcm_response_headers(content_type: str) -> int:
    if not content_type.lower().startswith("audio/l16"):
        raise YarnGPTServiceError("YarnGPT returned an unsupported audio format.")
    rate = re.search(r"(?:^|;)\s*rate\s*=\s*(\d+)", content_type, re.IGNORECASE)
    if rate is None or int(rate.group(1)) <= 0:
        raise YarnGPTServiceError("YarnGPT returned audio without a valid sample rate.")
    channels = re.search(r"(?:^|;)\s*channels\s*=\s*(\d+)", content_type, re.IGNORECASE)
    if channels is None or int(channels.group(1)) != 1:
        raise YarnGPTServiceError("YarnGPT returned audio that is not mono.")
    return int(rate.group(1))


async def _http_error_message(response: httpx2.Response) -> str:
    code = ""
    try:
        body = json.loads(await response.aread())
        error = body.get("error") if isinstance(body, dict) else None
        if isinstance(error, dict):
            code = str(error.get("code", ""))
    except (UnicodeDecodeError, json.JSONDecodeError, httpx2.HTTPError):
        pass
    return _safe_provider_message(response.status_code, code)


async def stream_tts_audio(
    text: str,
    language: str,
) -> AsyncIterator[tuple[int, bytes]]:
    api_key = _require_api_key()
    payload = _tts_payload(text.strip(), language)
    if not payload["text"]:
        raise YarnGPTServiceError("There is no medical response to synthesize.")

    url = f"{settings.yarngpt_base_url}{TTS_PATH}"
    headers = {"Authorization": f"Bearer {api_key}"}
    try:
        async with httpx2.AsyncClient(timeout=60) as client:
            async with client.stream(
                "POST",
                url,
                json=payload,
                headers=headers,
            ) as response:
                if not 200 <= response.status_code < 300:
                    logger.warning("YarnGPT TTS failed with status %s", response.status_code)
                    raise YarnGPTServiceError(await _http_error_message(response))

                sample_rate = _parse_pcm_response_headers(
                    response.headers.get("content-type", "")
                )
                raw_content_length = response.headers.get("content-length")
                try:
                    content_length = (
                        int(raw_content_length) if raw_content_length is not None else None
                    )
                except ValueError as exc:
                    raise YarnGPTServiceError(
                        "YarnGPT returned invalid audio length metadata."
                    ) from exc
                if content_length is not None and content_length <= 0:
                    raise YarnGPTServiceError("YarnGPT returned an empty audio response.")

                audio_chunks = response.aiter_raw(chunk_size=TTS_STREAM_CHUNK_BYTES)
                pending = bytearray()
                received_bytes = 0
                async for first_chunk in audio_chunks:
                    if first_chunk:
                        pending.extend(first_chunk)
                        received_bytes += len(first_chunk)
                    if len(pending) >= 2:
                        break
                if len(pending) < 2:
                    raise YarnGPTServiceError("YarnGPT returned an empty audio response.")

                chunk_size = min(len(pending) & ~1, TTS_STREAM_CHUNK_BYTES)
                yield sample_rate, bytes(pending[:chunk_size])
                del pending[:chunk_size]

                async for audio_chunk in audio_chunks:
                    if not audio_chunk:
                        continue
                    pending.extend(audio_chunk)
                    received_bytes += len(audio_chunk)
                    while len(pending) >= TTS_STREAM_CHUNK_BYTES:
                        yield sample_rate, bytes(pending[:TTS_STREAM_CHUNK_BYTES])
                        del pending[:TTS_STREAM_CHUNK_BYTES]
                if content_length is not None and received_bytes != content_length:
                    raise YarnGPTServiceError(
                        "YarnGPT returned a truncated audio response."
                    )
                if len(pending) % 2:
                    raise YarnGPTServiceError("YarnGPT returned incomplete PCM audio.")
                if pending:
                    yield sample_rate, bytes(pending)
    except httpx2.HTTPError as exc:
        logger.warning("YarnGPT TTS request failed: %s", exc.__class__.__name__)
        raise YarnGPTServiceError(
            "YarnGPT speech synthesis is temporarily unavailable."
        ) from exc
