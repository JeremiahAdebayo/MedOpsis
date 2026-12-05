import asyncio
import json
from collections.abc import Mapping
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.websockets import WebSocketState
from google.genai import types

from app.api.dependencies import get_user_from_token
from app.database.database import get_db
from app.models import User
from app.services.conversations import (
    load_conversation_history,
    save_conversation_turn,
)
from app.services.gemini import (
    GeminiConfigurationError,
    GeminiServiceError,
    generate_medical_response,
)
from app.services.gemini_live import (
    GeminiLiveConfigurationError,
    GeminiLiveServiceError,
    connect_gemini_live_session,
)
from app.services import yarngpt
from app.services.yarngpt import (
    ASRLimits,
    ASR_MAX_MESSAGE_BYTES,
    AudioPacer,
    YarnGPTConfigurationError,
    YarnGPTServiceError,
    connect_asr,
    parse_asr_limits,
    parse_asr_message,
    stream_tts_audio,
)
from websockets.exceptions import WebSocketException

router = APIRouter()

AUTH_TIMEOUT_SECONDS = 10
CONFIGURE_TIMEOUT_SECONDS = 0.5
ASR_START_TIMEOUT_SECONDS = 10
SUPPORTED_LANGUAGES = {"en", "yo", "ha", "ig"}


class VoiceConfigurationError(Exception):
    """Raised when a client sends invalid voice configuration."""


class VoiceSocket:
    def __init__(self, websocket: WebSocket) -> None:
        self.websocket = websocket
        self._send_lock = asyncio.Lock()

    async def receive(self) -> dict[str, Any]:
        return await self.websocket.receive()

    async def send_json(self, message: dict[str, Any]) -> None:
        async with self._send_lock:
            await self.websocket.send_json(message)

    async def send_bytes(self, data: bytes) -> None:
        async with self._send_lock:
            await self.websocket.send_bytes(data)

    @property
    def connected(self) -> bool:
        return (
            self.websocket.client_state == WebSocketState.CONNECTED
            and self.websocket.application_state == WebSocketState.CONNECTED
        )

    async def close(self, code: int) -> None:
        if self.connected:
            await self.websocket.close(code=code)


async def _authenticate_websocket(
    websocket: WebSocket,
    database: Session,
) -> User | None:
    try:
        event = await asyncio.wait_for(
            websocket.receive(),
            timeout=AUTH_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError:
        await websocket.close(code=4401, reason="Authentication required")
        return None

    if event.get("type") == "websocket.disconnect":
        return None

    text = event.get("text")
    if text is None:
        await websocket.close(code=4401, reason="Authentication required")
        return None

    try:
        message = json.loads(text)
    except json.JSONDecodeError:
        await websocket.close(code=4401, reason="Invalid authentication message")
        return None

    if not isinstance(message, dict) or message.get("type") != "auth":
        await websocket.close(code=4401, reason="Authentication required")
        return None

    token = message.get("token")
    if not isinstance(token, str) or not token:
        await websocket.close(code=4401, reason="Authentication required")
        return None

    user = get_user_from_token(token, database)

    if user is None:
        await websocket.close(code=4401, reason="Invalid authentication token")
        return None
    return user


async def _read_configuration(
    socket: VoiceSocket,
) -> tuple[str, UUID, dict[str, Any] | None] | None:
    try:
        event = await asyncio.wait_for(
            socket.receive(),
            timeout=CONFIGURE_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError:
        return "en", uuid4(), None

    if event.get("type") == "websocket.disconnect":
        return None

    text = event.get("text")
    if text is None:
        return "en", uuid4(), event

    try:
        message = json.loads(text)
    except json.JSONDecodeError:
        return "en", uuid4(), event

    if not isinstance(message, dict) or message.get("type") != "configure":
        return "en", uuid4(), event

    language = message.get("language") or "en"
    if not isinstance(language, str) or language not in SUPPORTED_LANGUAGES:
        raise VoiceConfigurationError("Unsupported voice language.")

    raw_conversation_id = message.get("conversation_id")
    if raw_conversation_id is None:
        conversation_id = uuid4()
    else:
        try:
            conversation_id = UUID(str(raw_conversation_id))
        except ValueError as exc:
            raise VoiceConfigurationError("Invalid conversation ID.") from exc

    return language, conversation_id, None


async def _send_error(socket: VoiceSocket, message: str) -> None:
    if socket.connected:
        try:
            await socket.send_json({"type": "error", "message": message})
        except WebSocketDisconnect:
            return


def _client_control_message(event: Mapping[str, Any]) -> dict[str, Any] | None:
    text = event.get("text")
    if not isinstance(text, str):
        return None
    try:
        message = json.loads(text)
    except json.JSONDecodeError:
        return None
    return message if isinstance(message, dict) else None


async def _receive_gemini_audio(
    socket: VoiceSocket,
    session: Any,
    first_event: dict[str, Any] | None = None,
) -> None:
    event = first_event
    while True:
        if event is None:
            event = await socket.receive()
        if event.get("type") == "websocket.disconnect":
            await session.send_realtime_input(audio_stream_end=True)
            return

        audio = event.get("bytes")
        if audio is not None:
            await session.send_realtime_input(
                audio=types.Blob(data=audio, mime_type="audio/pcm;rate=16000")
            )
            event = None
            continue

        message = _client_control_message(event)
        if message is None:
            await _send_error(socket, "Send PCM audio or a valid JSON control message.")
        elif message.get("type") == "end":
            await session.send_realtime_input(audio_stream_end=True)
            return
        elif message.get("type") == "end_turn":
            await session.send_realtime_input(audio_stream_end=True)
        elif message.get("type") == "start_turn":
            continue
        else:
            await _send_error(socket, "Unsupported voice control message.")
        event = None


async def _forward_gemini_responses(
    socket: VoiceSocket,
    session: Any,
) -> None:
    while True:
        interaction_completed = False
        async for response in session.receive():
            server_content = getattr(response, "server_content", None)
            if server_content is None:
                continue

            output_transcription = getattr(
                server_content,
                "output_transcription",
                None,
            )
            transcript_text = getattr(output_transcription, "text", None)
            input_transcription = getattr(server_content, "input_transcription", None)
            input_text = getattr(input_transcription, "text", None)
            if input_text:
                await socket.send_json(
                    {"type": "transcript", "speaker": "user", "text": input_text}
                )
            if transcript_text:
                await socket.send_json(
                    {
                        "type": "transcript",
                        "speaker": "assistant",
                        "text": transcript_text,
                    }
                )

            model_turn = getattr(server_content, "model_turn", None)
            for part in getattr(model_turn, "parts", None) or []:
                inline_data = getattr(part, "inline_data", None)
                audio_data = getattr(inline_data, "data", None)
                if audio_data:
                    await socket.send_bytes(audio_data)

            interaction_status = getattr(
                server_content,
                "interaction_status",
                None,
            )
            if (
                interaction_status is not None
                and interaction_status
                != types.InteractionStatus.INTERACTION_STATUS_UNSPECIFIED
            ):
                interaction_completed = (
                    interaction_status == types.InteractionStatus.IDLE
                )
            else:
                interaction_completed = bool(
                    getattr(server_content, "turn_complete", False)
                )

            if interaction_completed:
                await socket.send_json({"type": "turn_complete"})

        if not interaction_completed:
            raise GeminiLiveServiceError(
                "The Gemini Live response stream ended unexpectedly."
            )


async def _run_gemini_session(
    socket: VoiceSocket,
    session: Any,
    first_event: dict[str, Any] | None,
) -> None:
    audio_task = asyncio.create_task(
        _receive_gemini_audio(socket, session, first_event)
    )
    response_task = asyncio.create_task(_forward_gemini_responses(socket, session))
    try:
        done, _ = await asyncio.wait(
            {audio_task, response_task},
            return_when=asyncio.FIRST_COMPLETED,
        )
        for task in done:
            if task.cancelled():
                continue
            exception = task.exception()
            if exception is not None:
                raise exception
    finally:
        for task in (audio_task, response_task):
            if not task.done():
                task.cancel()
        await asyncio.gather(audio_task, response_task, return_exceptions=True)


class IncomingVoiceEvents:
    def __init__(
        self,
        socket: VoiceSocket,
        first_event: dict[str, Any] | None,
    ) -> None:
        self.queue: asyncio.Queue[tuple[str, dict[str, Any] | None]] = asyncio.Queue(
            maxsize=1
        )
        if first_event is not None:
            self.queue.put_nowait(("client", first_event))
        self.reader_task = asyncio.create_task(self._read(socket))
        self.pending_task = asyncio.create_task(self.queue.get())

    async def _read(self, socket: VoiceSocket) -> None:
        try:
            while True:
                event = await socket.receive()
                if event.get("type") == "websocket.disconnect":
                    await self.queue.put(("disconnect", None))
                    return
                audio = event.get("bytes")
                if audio is not None and len(audio) > ASR_MAX_MESSAGE_BYTES:
                    await self.queue.put(("oversized_audio", None))
                    continue
                await self.queue.put(("client", event))
        except WebSocketDisconnect:
            await self.queue.put(("disconnect", None))

    async def next(self) -> tuple[str, dict[str, Any] | None]:
        result = await self.pending_task
        self.pending_task = asyncio.create_task(self.queue.get())
        return result

    async def wait_for(
        self,
        task: asyncio.Task[Any],
    ) -> tuple[tuple[str, dict[str, Any] | None] | None, bool]:
        done, _ = await asyncio.wait(
            {self.pending_task, task},
            return_when=asyncio.FIRST_COMPLETED,
        )
        event = await self.next() if self.pending_task in done else None
        return event, task in done

    async def close(self) -> None:
        for task in (self.reader_task, self.pending_task):
            if not task.done():
                task.cancel()
        await asyncio.gather(
            self.reader_task,
            self.pending_task,
            return_exceptions=True,
        )


async def _read_asr_events(
    connection: Any,
    queue: asyncio.Queue[tuple[str, Any]],
) -> None:
    try:
        while True:
            await queue.put(("message", await connection.recv()))
    except (OSError, TimeoutError, WebSocketException):
        await queue.put(
            (
                "failure",
                YarnGPTServiceError(
                    "YarnGPT speech recognition disconnected unexpectedly."
                ),
            )
        )


async def _start_asr(
    connection: Any,
    socket: VoiceSocket,
    language: str,
) -> ASRLimits:
    await connection.send(yarngpt.build_asr_start_message())
    try:
        while True:
            raw_message = await asyncio.wait_for(
                connection.recv(),
                timeout=ASR_START_TIMEOUT_SECONDS,
            )
            message = parse_asr_message(raw_message)
            message_type = message.get("type")
            if message_type == "error":
                raise YarnGPTServiceError("YarnGPT could not start speech recognition.")
            if message_type == "started":
                await socket.send_json(
                    {
                        "type": "provider_status",
                        "provider": "yarngpt",
                        "status": "started",
                        "language": language,
                    }
                )
                return parse_asr_limits(message)
            if message_type == "done":
                raise YarnGPTServiceError(
                    "YarnGPT ended speech recognition before it started."
                )
            if message_type == "status":
                await socket.send_json(
                    {
                        "type": "provider_status",
                        "provider": "yarngpt",
                        "status": "connecting",
                        "language": language,
                    }
                )
    except asyncio.TimeoutError as exc:
        raise YarnGPTServiceError(
            "YarnGPT speech recognition did not start in time."
        ) from exc


def _final_segment_index(message: Mapping[str, Any], current: dict[int, str]) -> int:
    raw_index = message.get("segment", message.get("index"))
    try:
        return int(raw_index)
    except (TypeError, ValueError):
        return max(current, default=-1) + 1


async def _process_medical_turn(
    socket: VoiceSocket,
    database: Session,
    user_id: int,
    conversation_id: UUID,
    language: str,
    transcript: str,
) -> None:
    history = load_conversation_history(database, user_id, conversation_id)

    try:
        response_text = await asyncio.to_thread(
            generate_medical_response,
            transcript,
            language,
            history,
        )
    except GeminiConfigurationError:
        await _send_error(socket, "The medical AI service is not configured.")
        return
    except GeminiServiceError:
        await _send_error(
            socket,
            "The medical AI service is temporarily unavailable. Please try again.",
        )
        return

    try:
        save_conversation_turn(
            database=database,
            user_id=user_id,
            conversation_id=conversation_id,
            user_message=transcript,
            assistant_response=response_text,
            language=language,
        )
    except SQLAlchemyError:
        database.rollback()
        await _send_error(socket, "The conversation could not be saved.")
        return

    await socket.send_json(
        {"type": "response_text", "text": response_text, "language": language}
    )

    audio_stream = stream_tts_audio(response_text, language)
    audio_started = False
    try:
        try:
            sample_rate, first_chunk = await anext(audio_stream)
        except StopAsyncIteration:
            raise YarnGPTServiceError("YarnGPT returned an empty audio response.")

        await socket.send_json(
            {
                "type": "audio_start",
                "encoding": "pcm_s16le",
                "sample_rate": sample_rate,
                "channels": 1,
            }
        )
        audio_started = True
        await socket.send_bytes(first_chunk)
        async for chunk_sample_rate, audio_chunk in audio_stream:
            if chunk_sample_rate != sample_rate:
                raise YarnGPTServiceError(
                    "YarnGPT changed audio sample rate during the response."
                )
            await socket.send_bytes(audio_chunk)
        await socket.send_json({"type": "audio_end"})
        audio_started = False
    except YarnGPTServiceError as exc:
        if audio_started:
            await socket.send_json({"type": "audio_end"})
        await _send_error(socket, str(exc))
    finally:
        await audio_stream.aclose()


async def _complete_medical_turn(
    socket: VoiceSocket,
    incoming: IncomingVoiceEvents,
    database: Session,
    user_id: int,
    conversation_id: UUID,
    language: str,
    transcript: str,
) -> bool:
    processing_task = asyncio.create_task(
        _process_medical_turn(
            socket,
            database,
            user_id,
            conversation_id,
            language,
            transcript,
        )
    )
    while True:
        event, processing_done = await incoming.wait_for(processing_task)
        if event is not None:
            event_type, client_event = event
            if event_type == "disconnect":
                processing_task.cancel()
                await asyncio.gather(processing_task, return_exceptions=True)
                return True
            if client_event is not None:
                await _send_error(
                    socket,
                    "Wait for the current response to finish before starting another turn.",
                )
        if processing_done:
            await processing_task
            return False


async def _run_yarngpt_turn(
    socket: VoiceSocket,
    incoming: IncomingVoiceEvents,
    database: Session,
    user_id: int,
    conversation_id: UUID,
    language: str,
) -> bool:
    async with connect_asr() as connection:
        limits = await _start_asr(connection, socket, language)
        await socket.send_json(
            {"type": "turn_started", "provider": "yarngpt", "language": language}
        )
        asr_queue: asyncio.Queue[tuple[str, Any]] = asyncio.Queue(maxsize=16)
        asr_reader_task = asyncio.create_task(_read_asr_events(connection, asr_queue))
        asr_pending_task = asyncio.create_task(asr_queue.get())
        pacer = AudioPacer(limits)
        final_segments: dict[int, str] = {}
        finalized = False
        transcript = ""

        try:
            while True:
                client_event, asr_done = await incoming.wait_for(asr_pending_task)
                if client_event is not None:
                    event_type, raw_event = client_event
                    if event_type == "disconnect":
                        return True
                    if event_type == "oversized_audio":
                        await _send_error(
                            socket,
                            "PCM audio messages must not exceed 65,536 bytes.",
                        )
                        return False
                    if raw_event is None:
                        continue

                    audio = raw_event.get("bytes")
                    if audio is not None:
                        if finalized:
                            await _send_error(
                                socket,
                                "Audio cannot be sent after end_turn.",
                            )
                        elif len(audio) % 2:
                            await _send_error(
                                socket,
                                "Audio chunks must contain complete 16-bit PCM samples.",
                            )
                        elif audio:
                            await pacer.send(connection, audio)
                    else:
                        message = _client_control_message(raw_event)
                        if message is None:
                            await _send_error(
                                socket,
                                "Send PCM audio or a valid JSON control message.",
                            )
                        elif message.get("type") == "end_turn":
                            if finalized:
                                await _send_error(
                                    socket,
                                    "This voice turn is already ending.",
                                )
                            else:
                                await connection.send(
                                    json.dumps({"type": "finalize"})
                                )
                                finalized = True
                        elif message.get("type") == "start_turn":
                            await _send_error(
                                socket,
                                "A voice turn is already in progress.",
                            )
                        else:
                            await _send_error(
                                socket,
                                "Unsupported voice control message.",
                            )

                if asr_done:
                    event_type, payload = asr_pending_task.result()
                    asr_pending_task = asyncio.create_task(asr_queue.get())
                    if event_type == "failure":
                        raise payload

                    message = parse_asr_message(payload)
                    message_type = message.get("type")
                    if message_type == "status":
                        await socket.send_json(
                            {
                                "type": "provider_status",
                                "provider": "yarngpt",
                                "status": "processing",
                                "language": language,
                            }
                        )
                    elif message_type == "partial":
                        partial_text = message.get("text")
                        if isinstance(partial_text, str) and partial_text:
                            await socket.send_json(
                                {
                                    "type": "transcript",
                                    "text": partial_text,
                                    "language": language,
                                    "partial": True,
                                }
                            )
                    elif message_type == "final":
                        final_text = message.get("text")
                        if isinstance(final_text, str) and final_text:
                            segment = _final_segment_index(message, final_segments)
                            final_segments[segment] = final_text
                            await socket.send_json(
                                {
                                    "type": "transcript",
                                    "text": final_text,
                                    "language": language,
                                    "final": True,
                                    "segment": segment,
                                }
                            )
                    elif message_type == "done":
                        reason = message.get("reason")
                        if reason == "credit_exhausted":
                            raise YarnGPTServiceError(
                                "YarnGPT has insufficient credits to process this request."
                            )
                        if reason == "idle_timeout":
                            raise YarnGPTServiceError(
                                "YarnGPT ended the stream after inactivity. Start a new turn."
                            )
                        if reason == "max_duration":
                            raise YarnGPTServiceError(
                                "YarnGPT reached the maximum stream duration. Start a new turn."
                            )
                        if not finalized or reason != "finalized":
                            raise YarnGPTServiceError(
                                "Speech recognition ended before the turn was finalized."
                            )
                        transcript = " ".join(
                            final_segments[index]
                            for index in sorted(final_segments)
                        ).strip()
                        break
        finally:
            for task in (asr_reader_task, asr_pending_task):
                if not task.done():
                    task.cancel()
            await asyncio.gather(
                asr_reader_task,
                asr_pending_task,
                return_exceptions=True,
            )

    if not transcript:
        await _send_error(socket, "No speech was transcribed. Please try again.")
        return False

    await socket.send_json(
        {
            "type": "transcript",
            "text": transcript,
            "language": language,
            "complete": True,
        }
    )
    return await _complete_medical_turn(
        socket,
        incoming,
        database,
        user_id,
        conversation_id,
        language,
        transcript,
    )


async def _run_yarngpt_session(
    socket: VoiceSocket,
    database: Session,
    user: User,
    conversation_id: UUID,
    first_event: dict[str, Any] | None,
    language: str,
) -> None:
    incoming = IncomingVoiceEvents(socket, first_event)
    try:
        while True:
            event_type, raw_event = await incoming.next()
            if event_type == "disconnect":
                return
            if event_type == "oversized_audio":
                await _send_error(
                    socket,
                    "PCM audio messages must not exceed 65,536 bytes.",
                )
                continue
            if raw_event is None:
                continue
            message = _client_control_message(raw_event)
            if message is None:
                await _send_error(
                    socket,
                    "Send start_turn before sending audio.",
                )
                continue
            if message.get("type") != "start_turn":
                await _send_error(socket, "Send start_turn to begin a voice turn.")
                continue
            try:
                disconnected = await _run_yarngpt_turn(
                    socket,
                    incoming,
                    database,
                    user.id,
                    conversation_id,
                    language,
                )
            except YarnGPTConfigurationError as exc:
                await _send_error(socket, str(exc))
                return
            except YarnGPTServiceError as exc:
                await _send_error(socket, str(exc))
                continue
            if disconnected:
                return
    finally:
        await incoming.close()


@router.websocket("/ws/voice")
async def voice_websocket(
    websocket: WebSocket,
    database: Session = Depends(get_db),
) -> None:
    await websocket.accept()
    user = await _authenticate_websocket(websocket, database)
    if user is None:
        return

    socket = VoiceSocket(websocket)
    try:
        configuration = await _read_configuration(socket)
        if configuration is None:
            return
        language, conversation_id, first_event = configuration

        if language == "en":
            async with connect_gemini_live_session() as session:
                await socket.send_json(
                    {
                        "type": "ready",
                        "input_format": "pcm_s16le",
                        "input_sample_rate": 16000,
                        "output_format": "pcm_s16le",
                        "channels": 1,
                        "output_sample_rate": 24000,
                    }
                )
                await _run_gemini_session(socket, session, first_event)
            return

        if not yarngpt.is_configured():
            raise YarnGPTConfigurationError("YARNGPT_API_KEY is not configured.")

        await socket.send_json(
            {
                "type": "ready",
                "language": language,
                "provider": "yarngpt",
                "input_format": "pcm_s16le",
                "input_sample_rate": 16000,
                "channels": 1,
                "conversation_id": str(conversation_id),
            }
        )
        await _run_yarngpt_session(
            socket,
            database,
            user,
            conversation_id,
            first_event,
            language,
        )
    except VoiceConfigurationError as exc:
        await _send_error(socket, str(exc))
        await socket.close(code=1008)
    except (GeminiLiveConfigurationError, YarnGPTConfigurationError) as exc:
        await _send_error(socket, str(exc))
        await socket.close(code=1011)
    except (GeminiLiveServiceError, YarnGPTServiceError):
        await _send_error(
            socket,
            "Voice service is temporarily unavailable.",
        )
        await socket.close(code=1011)
    except WebSocketDisconnect:
        return
    finally:
        await socket.close(code=1000)
