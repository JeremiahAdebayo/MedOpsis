import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone
from threading import Event
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import jwt
import pytest
from fastapi import WebSocketDisconnect
from google.genai.errors import APIError
from websockets.exceptions import InvalidStatus

from app.api import voice as voice_api
from app.config import settings
from app.services import gemini_live
from app.services.auth import ALGORITHM


def _login(client) -> str:
    signup = client.post(
        "/api/auth/signup",
        json={
            "full_name": "Voice Test Patient",
            "email": "voice-patient@example.com",
            "password": "voice-test-password",
        },
    )
    assert signup.status_code == 201
    login = client.post(
        "/api/auth/login",
        json={
            "email": "voice-patient@example.com",
            "password": "voice-test-password",
        },
    )
    assert login.status_code == 200
    return login.json()["access_token"]


def _live_response():
    return SimpleNamespace(
        server_content=SimpleNamespace(
            input_transcription=SimpleNamespace(text="I have a headache."),
            output_transcription=SimpleNamespace(text="I am sorry you have a headache."),
            model_turn=SimpleNamespace(
                parts=[
                    SimpleNamespace(
                        inline_data=SimpleNamespace(data=b"\x10\x00\x11\x00")
                    ),
                    SimpleNamespace(
                        inline_data=SimpleNamespace(data=b"\x12\x00\x13\x00")
                    ),
                ]
            ),
        )
    )


def _completed_live_response(turn_number: int):
    return SimpleNamespace(
        server_content=SimpleNamespace(
            input_transcription=SimpleNamespace(text=f"Question {turn_number}."),
            output_transcription=SimpleNamespace(text=f"Answer {turn_number}."),
            model_turn=SimpleNamespace(
                parts=[
                    SimpleNamespace(
                        inline_data=SimpleNamespace(
                            data=bytes((turn_number, 0, turn_number + 1, 0))
                        )
                    )
                ]
            ),
            turn_complete=True,
        )
    )


class FakeLiveSession:
    def __init__(self, respond_to_audio: bool = True) -> None:
        self.received_inputs = []
        self.responses = asyncio.Queue()
        self.respond_to_audio = respond_to_audio
        self.closed = False
        self.closed_event = Event()

    async def send_realtime_input(self, **kwargs) -> None:
        self.received_inputs.append(kwargs)
        if "audio" in kwargs and self.respond_to_audio:
            self.responses.put_nowait(_live_response())

    async def receive(self):
        while True:
            yield await self.responses.get()


class TurnScopedFakeLiveSession(FakeLiveSession):
    async def send_realtime_input(self, **kwargs) -> None:
        self.received_inputs.append(kwargs)
        if "audio" in kwargs:
            turn_number = sum("audio" in item for item in self.received_inputs)
            self.responses.put_nowait(_completed_live_response(turn_number))

    async def receive(self):
        while True:
            response = await self.responses.get()
            yield response
            if response.server_content.turn_complete:
                return


def _install_fake_session(monkeypatch, session: FakeLiveSession) -> None:
    @asynccontextmanager
    async def fake_connect():
        try:
            yield session
        finally:
            session.closed = True
            session.closed_event.set()

    monkeypatch.setattr(voice_api, "connect_gemini_live_session", fake_connect)


def test_gemini_live_session_uses_configured_model_and_medical_instructions(
    monkeypatch,
) -> None:
    session = FakeLiveSession()
    captured = {}
    client_options = {}
    closed = []

    async def close_client() -> None:
        closed.append(True)

    @asynccontextmanager
    async def fake_sdk_connect(*, model, config):
        captured["model"] = model
        captured["config"] = config
        yield session

    live_api = SimpleNamespace(connect=fake_sdk_connect)
    aio_client = SimpleNamespace(
        live=live_api,
        aclose=AsyncMock(side_effect=close_client),
    )

    def fake_client(**kwargs):
        client_options.update(kwargs)
        return SimpleNamespace(aio=aio_client)

    monkeypatch.setattr(
        gemini_live.genai,
        "Client",
        fake_client,
    )

    async def exercise() -> None:
        async with gemini_live.connect_gemini_live_session() as connected:
            assert connected is session

    asyncio.run(exercise())

    config = captured["config"]
    assert captured["model"] == "gemini-3.8-live"
    assert client_options["http_options"] == {"api_version": "v1beta"}
    assert config.response_modalities == ["AUDIO"]
    assert config.speech_config.language_code == "en-US"
    assert config.input_audio_transcription is not None
    assert config.output_audio_transcription is not None
    assert "Never claim to provide a confirmed diagnosis" in config.system_instruction
    assert "Respond in clear, simple, conversational English" in config.system_instruction
    assert closed == [True]

def test_gemini_live_provider_error_is_wrapped(monkeypatch) -> None:
    @asynccontextmanager
    async def failing_connect(**kwargs):
        raise APIError(503, {"error": {"message": "provider details"}})
        yield  # pragma: no cover

    aio_client = SimpleNamespace(
        live=SimpleNamespace(connect=failing_connect),
        aclose=AsyncMock(),
    )
    monkeypatch.setattr(
        gemini_live.genai,
        "Client",
        lambda **kwargs: SimpleNamespace(aio=aio_client),
    )

    async def exercise() -> None:
        with pytest.raises(gemini_live.GeminiLiveServiceError):
            async with gemini_live.connect_gemini_live_session():
                pass

    asyncio.run(exercise())


def test_gemini_live_handshake_error_is_wrapped(monkeypatch) -> None:
    @asynccontextmanager
    async def failing_connect(**kwargs):
        raise InvalidStatus(None)
        yield  # pragma: no cover

    aio_client = SimpleNamespace(
        live=SimpleNamespace(connect=failing_connect),
        aclose=AsyncMock(),
    )
    monkeypatch.setattr(
        gemini_live.genai,
        "Client",
        lambda **kwargs: SimpleNamespace(aio=aio_client),
    )

    async def exercise() -> None:
        with pytest.raises(gemini_live.GeminiLiveServiceError):
            async with gemini_live.connect_gemini_live_session():
                pass

    asyncio.run(exercise())


@pytest.mark.parametrize(
    "first_message",
    [
        {"type": "auth", "token": "not-a-valid-jwt"},
        {"type": "auth"},
        {"type": "other", "token": "not-a-valid-jwt"},
        "expired",
        "{malformed-json",
        b"not-json",
    ],
)
def test_voice_rejects_invalid_or_malformed_auth(client, monkeypatch, first_message) -> None:
    connect = Mock(side_effect=AssertionError("Gemini must not start before auth"))
    monkeypatch.setattr(voice_api, "connect_gemini_live_session", connect)
    if first_message == "expired":
        expired_token = jwt.encode(
            {
                "sub": "1",
                "exp": datetime.now(timezone.utc) - timedelta(seconds=1),
            },
            settings.secret_key,
            algorithm=ALGORITHM,
        )
        first_message = {"type": "auth", "token": expired_token}

    with client.websocket_connect("/ws/voice") as websocket:
        if isinstance(first_message, bytes):
            websocket.send_bytes(first_message)
        elif isinstance(first_message, str):
            websocket.send_text(first_message)
        else:
            websocket.send_json(first_message)
        with pytest.raises(WebSocketDisconnect) as disconnect:
            websocket.receive_json()
        assert disconnect.value.code == 4401

    connect.assert_not_called()


def test_voice_disconnect_before_auth_is_clean(client, monkeypatch) -> None:
    connect = Mock(side_effect=AssertionError("Gemini must not start before auth"))
    monkeypatch.setattr(voice_api, "connect_gemini_live_session", connect)

    with client.websocket_connect("/ws/voice") as websocket:
        websocket.close()

    connect.assert_not_called()


def test_voice_missing_auth_message_times_out(client, monkeypatch) -> None:
    connect = Mock(side_effect=AssertionError("Gemini must not start before auth"))
    monkeypatch.setattr(voice_api, "connect_gemini_live_session", connect)
    monkeypatch.setattr(voice_api, "AUTH_TIMEOUT_SECONDS", 0.01)

    with client.websocket_connect("/ws/voice") as websocket:
        with pytest.raises(WebSocketDisconnect) as disconnect:
            websocket.receive_json()
        assert disconnect.value.code == 4401

    connect.assert_not_called()


def test_voice_forwards_pcm_and_gemini_transcripts(client, monkeypatch) -> None:
    token = _login(client)
    session = FakeLiveSession()
    _install_fake_session(monkeypatch, session)

    with client.websocket_connect("/ws/voice") as websocket:
        websocket.send_json({"type": "auth", "token": token})
        ready = websocket.receive_json()
        assert ready == {
            "type": "ready",
            "input_format": "pcm_s16le",
            "input_sample_rate": 16000,
            "output_format": "pcm_s16le",
            "output_sample_rate": 24000,
            "channels": 1,
        }

        websocket.send_bytes(b"\x01\x00\x02\x00")
        input_transcript = websocket.receive_json()
        output_transcript = websocket.receive_json()
        audio = websocket.receive_bytes()
        following_audio = websocket.receive_bytes()

        assert input_transcript == {
            "type": "transcript",
            "speaker": "user",
            "text": "I have a headache.",
        }
        assert output_transcript == {
            "type": "transcript",
            "speaker": "assistant",
            "text": "I am sorry you have a headache.",
        }
        assert audio == b"\x10\x00\x11\x00"
        assert following_audio == b"\x12\x00\x13\x00"
        forwarded_audio = session.received_inputs[0]["audio"]
        assert forwarded_audio.data == b"\x01\x00\x02\x00"
        assert forwarded_audio.mime_type == "audio/pcm;rate=16000"

        websocket.send_json({"type": "end"})

    assert session.received_inputs[-1] == {"audio_stream_end": True}
    assert session.closed


def test_gemini_live_session_remains_open_across_completed_turns(
    client,
    monkeypatch,
) -> None:
    token = _login(client)
    session = TurnScopedFakeLiveSession()
    _install_fake_session(monkeypatch, session)

    with client.websocket_connect("/ws/voice") as websocket:
        websocket.send_json({"type": "auth", "token": token})
        assert websocket.receive_json()["type"] == "ready"

        for turn_number in (1, 2):
            websocket.send_bytes(bytes((turn_number, 0)))

            assert websocket.receive_json() == {
                "type": "transcript",
                "speaker": "user",
                "text": f"Question {turn_number}.",
            }
            assert websocket.receive_json() == {
                "type": "transcript",
                "speaker": "assistant",
                "text": f"Answer {turn_number}.",
            }
            assert websocket.receive_bytes() == bytes(
                (turn_number, 0, turn_number + 1, 0)
            )
            assert websocket.receive_json() == {"type": "turn_complete"}
            assert not session.closed

        websocket.send_json({"type": "end"})
        with pytest.raises(WebSocketDisconnect) as disconnect:
            websocket.receive_json()
        assert disconnect.value.code == 1000

    assert session.received_inputs[-1] == {"audio_stream_end": True}
    assert session.closed


def test_voice_gemini_connection_failure_returns_safe_error(client, monkeypatch) -> None:
    token = _login(client)

    @asynccontextmanager
    async def failing_connect():
        raise gemini_live.GeminiLiveServiceError("sensitive provider detail")
        yield  # pragma: no cover

    monkeypatch.setattr(voice_api, "connect_gemini_live_session", failing_connect)

    with client.websocket_connect("/ws/voice") as websocket:
        websocket.send_json({"type": "auth", "token": token})
        error = websocket.receive_json()
        assert error == {
            "type": "error",
            "message": "Voice service is temporarily unavailable.",
        }
        with pytest.raises(WebSocketDisconnect) as disconnect:
            websocket.receive_json()
        assert disconnect.value.code == 1011


def test_voice_client_disconnect_cleans_up_session(client, monkeypatch) -> None:
    token = _login(client)
    session = FakeLiveSession(respond_to_audio=False)
    _install_fake_session(monkeypatch, session)

    with client.websocket_connect("/ws/voice") as websocket:
        websocket.send_json({"type": "auth", "token": token})
        assert websocket.receive_json()["type"] == "ready"
        websocket.close()
        assert session.closed_event.wait(timeout=1)

    assert session.closed
