import asyncio
import json
from contextlib import asynccontextmanager
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import WebSocketDisconnect

from app.api import voice as voice_api
from app.services import yarngpt
from app.services.gemini import GeminiServiceError
from app.services.yarngpt import YarnGPTServiceError


def _login(client) -> str:
    signup = client.post(
        "/api/auth/signup",
        json={
            "full_name": "Voice Test Patient",
            "email": "yarngpt-voice-patient@example.com",
            "password": "voice-test-password",
        },
    )
    assert signup.status_code == 201
    login = client.post(
        "/api/auth/login",
        json={
            "email": "yarngpt-voice-patient@example.com",
            "password": "voice-test-password",
        },
    )
    assert login.status_code == 200
    return login.json()["access_token"]


class FakeASR:
    def __init__(
        self,
        final_segments: list[tuple[int, str]] | None = None,
        limits: dict[str, int | float] | None = None,
        done_reason: str = "finalized",
    ) -> None:
        self.messages: asyncio.Queue[str] = asyncio.Queue()
        self.final_segments = final_segments or []
        self.limits = limits or {}
        self.done_reason = done_reason
        self.audio: list[bytes] = []
        self.finalized = False
        self.closed = False

    async def send(self, payload: str | bytes) -> None:
        if isinstance(payload, bytes):
            self.audio.append(payload)
            return

        message = json.loads(payload)
        if message.get("type") == "start":
            await self.messages.put(
                json.dumps({"type": "started", "limits": self.limits})
            )
        elif message.get("type") == "finalize":
            self.finalized = True
            if self.final_segments:
                await self.messages.put(
                    json.dumps({"type": "partial", "text": "temporary"})
                )
            for segment, text in self.final_segments:
                await self.messages.put(
                    json.dumps(
                        {"type": "final", "segment": segment, "text": text}
                    )
                )
            await self.messages.put(
                json.dumps({"type": "done", "reason": self.done_reason})
            )

    async def recv(self) -> str:
        return await self.messages.get()


def _install_asr(
    monkeypatch,
    segments_per_turn: list[list[tuple[int, str]]],
    done_reasons: list[str] | None = None,
) -> list[FakeASR]:
    connections: list[FakeASR] = []

    @asynccontextmanager
    async def fake_connect():
        index = len(connections)
        done_reason = done_reasons[index] if done_reasons else "finalized"
        connection = FakeASR(segments_per_turn[index], done_reason=done_reason)
        connections.append(connection)
        try:
            yield connection
        finally:
            connection.closed = True

    monkeypatch.setattr(voice_api, "connect_asr", fake_connect)
    monkeypatch.setattr(voice_api.yarngpt, "is_configured", lambda: True)
    return connections


async def _fake_tts_calls(calls: list[tuple[str, str]], text: str, language: str):
    calls.append((text, language))
    yield 44_100, b"\x10\x00"
    yield 44_100, b"\x11\x00"


def _receive_through_audio_end(websocket):
    json_events = []
    binary_audio = []
    while True:
        message = websocket.receive()
        if message.get("type") == "websocket.send" and message.get("bytes") is not None:
            binary_audio.append(message["bytes"])
        elif message.get("type") == "websocket.send":
            event = json.loads(message["text"])
            json_events.append(event)
            if event.get("type") == "audio_end":
                return json_events, binary_audio
        else:
            raise AssertionError(f"Unexpected WebSocket message: {message!r}")


@pytest.mark.parametrize("language", ["yo", "ha", "ig"])
def test_non_english_voice_routes_asr_gemini_and_tts(
    client,
    monkeypatch,
    language: str,
) -> None:
    token = _login(client)
    asr_connections = _install_asr(monkeypatch, [[(1, "second"), (0, "first")]])
    gemini_calls = []
    tts_calls = []

    def fake_gemini(message: str, selected_language: str, history=None) -> str:
        gemini_calls.append((message, selected_language, history))
        return f"medical answer in {selected_language}"

    monkeypatch.setattr(voice_api, "generate_medical_response", fake_gemini)
    monkeypatch.setattr(
        voice_api,
        "stream_tts_audio",
        lambda text, selected_language: _fake_tts_calls(
            tts_calls, text, selected_language
        ),
    )

    with client.websocket_connect("/ws/voice") as websocket:
        websocket.send_json({"type": "auth", "token": token})
        websocket.send_json({"type": "configure", "language": language})
        ready = websocket.receive_json()
        assert ready["language"] == language
        assert ready["provider"] == "yarngpt"
        assert not asr_connections

        websocket.send_json({"type": "start_turn"})
        websocket.receive_json()  # YarnGPT started status
        websocket.receive_json()  # Turn started
        websocket.send_bytes(b"\x01\x00\x02\x00")
        websocket.send_json({"type": "end_turn"})
        events, audio_chunks = _receive_through_audio_end(websocket)

        assert events[0] == {
            "type": "transcript",
            "text": "temporary",
            "language": language,
            "partial": True,
        }
        completed_transcript = next(
            event for event in events if event.get("complete") is True
        )
        response = next(
            event for event in events if event.get("type") == "response_text"
        )
        audio_start = next(
            event for event in events if event.get("type") == "audio_start"
        )
        assert completed_transcript["text"] == "first second"
        assert completed_transcript["language"] == language
        assert response["text"] == f"medical answer in {language}"
        assert response["language"] == language
        assert audio_start == {
            "type": "audio_start",
            "encoding": "pcm_s16le",
            "sample_rate": 44_100,
            "channels": 1,
        }
        assert audio_chunks == [b"\x10\x00", b"\x11\x00"]

    assert asr_connections[0].audio == [b"\x01\x00\x02\x00"]
    assert asr_connections[0].finalized
    assert asr_connections[0].closed
    assert gemini_calls == [("first second", language, [])]
    assert tts_calls == [(f"medical answer in {language}", language)]


def test_conversation_history_is_reused_between_voice_turns(
    client,
    monkeypatch,
) -> None:
    token = _login(client)
    asr_connections = _install_asr(
        monkeypatch,
        [[(0, "first question")], [(0, "second question")]],
    )
    gemini_calls = []
    tts_calls = []

    def fake_gemini(message: str, language: str, history=None) -> str:
        gemini_calls.append((message, language, history))
        return f"answer {len(gemini_calls)}"

    monkeypatch.setattr(voice_api, "generate_medical_response", fake_gemini)
    monkeypatch.setattr(
        voice_api,
        "stream_tts_audio",
        lambda text, language: _fake_tts_calls(tts_calls, text, language),
    )

    with client.websocket_connect("/ws/voice") as websocket:
        websocket.send_json({"type": "auth", "token": token})
        websocket.send_json({"type": "configure", "language": "yo"})
        assert websocket.receive_json()["provider"] == "yarngpt"

        for _ in range(2):
            websocket.send_json({"type": "start_turn"})
            websocket.receive_json()
            websocket.receive_json()
            websocket.send_bytes(b"\x01\x00")
            websocket.send_json({"type": "end_turn"})
            _receive_through_audio_end(websocket)

        websocket.close()

    assert len(asr_connections) == 2
    assert all(connection.closed for connection in asr_connections)
    assert gemini_calls[0] == ("first question", "yo", [])
    assert gemini_calls[1][0:2] == ("second question", "yo")
    assert gemini_calls[1][2] == [
        {"role": "user", "content": "first question"},
        {"role": "assistant", "content": "answer 1"},
    ]


def test_invalid_language_is_rejected_before_provider_setup(client, monkeypatch) -> None:
    token = _login(client)
    connect_gemini = Mock(side_effect=AssertionError("Gemini must not start"))
    connect_asr = Mock(side_effect=AssertionError("YarnGPT must not start"))
    monkeypatch.setattr(voice_api, "connect_gemini_live_session", connect_gemini)
    monkeypatch.setattr(voice_api, "connect_asr", connect_asr)

    with client.websocket_connect("/ws/voice") as websocket:
        websocket.send_json({"type": "auth", "token": token})
        websocket.send_json({"type": "configure", "language": "fr"})
        assert websocket.receive_json() == {
            "type": "error",
            "message": "Unsupported voice language.",
        }
        with pytest.raises(WebSocketDisconnect) as disconnect:
            websocket.receive_json()
        assert disconnect.value.code == 1008

    connect_gemini.assert_not_called()
    connect_asr.assert_not_called()


def test_missing_yarngpt_key_does_not_affect_english_or_start_provider(
    client,
    monkeypatch,
) -> None:
    token = _login(client)
    connect_asr = Mock(side_effect=AssertionError("YarnGPT must not start"))
    monkeypatch.setattr(voice_api, "connect_asr", connect_asr)
    monkeypatch.setattr(voice_api.yarngpt, "is_configured", lambda: False)

    with client.websocket_connect("/ws/voice") as websocket:
        websocket.send_json({"type": "auth", "token": token})
        websocket.send_json({"type": "configure", "language": "ha"})
        assert websocket.receive_json() == {
            "type": "error",
            "message": "YARNGPT_API_KEY is not configured.",
        }
        with pytest.raises(WebSocketDisconnect) as disconnect:
            websocket.receive_json()
        assert disconnect.value.code == 1011

    connect_asr.assert_not_called()


def test_invalid_jwt_is_rejected_before_yarngpt_initialization(
    client,
    monkeypatch,
) -> None:
    connect_asr = Mock(side_effect=AssertionError("YarnGPT must not start"))
    monkeypatch.setattr(voice_api, "connect_asr", connect_asr)

    with client.websocket_connect("/ws/voice") as websocket:
        websocket.send_json({"type": "auth", "token": "invalid-token"})
        with pytest.raises(WebSocketDisconnect) as disconnect:
            websocket.receive_json()
        assert disconnect.value.code == 4401

    connect_asr.assert_not_called()


def test_empty_transcription_does_not_call_gemini_or_tts(
    client,
    monkeypatch,
) -> None:
    token = _login(client)
    _install_asr(monkeypatch, [[]])
    generate = Mock(side_effect=AssertionError("Empty transcript must not reach Gemini"))
    synthesize = Mock(side_effect=AssertionError("Empty response must not reach TTS"))
    monkeypatch.setattr(voice_api, "generate_medical_response", generate)
    monkeypatch.setattr(voice_api, "stream_tts_audio", synthesize)

    with client.websocket_connect("/ws/voice") as websocket:
        websocket.send_json({"type": "auth", "token": token})
        websocket.send_json({"type": "configure", "language": "ig"})
        websocket.receive_json()
        websocket.send_json({"type": "start_turn"})
        websocket.receive_json()
        websocket.receive_json()
        websocket.send_json({"type": "end_turn"})
        assert websocket.receive_json() == {
            "type": "error",
            "message": "No speech was transcribed. Please try again.",
        }
        websocket.close()

    generate.assert_not_called()
    synthesize.assert_not_called()


def test_nonfinal_asr_done_reason_never_reaches_gemini(client, monkeypatch) -> None:
    token = _login(client)
    _install_asr(
        monkeypatch,
        [[(0, "partial question")]],
        done_reasons=["credit_exhausted"],
    )
    generate = Mock(side_effect=AssertionError("Incomplete transcript must not reach Gemini"))
    monkeypatch.setattr(voice_api, "generate_medical_response", generate)

    with client.websocket_connect("/ws/voice") as websocket:
        websocket.send_json({"type": "auth", "token": token})
        websocket.send_json({"type": "configure", "language": "yo"})
        websocket.receive_json()
        websocket.send_json({"type": "start_turn"})
        websocket.receive_json()
        websocket.receive_json()
        websocket.send_json({"type": "end_turn"})

        partial = websocket.receive_json()
        while partial.get("type") != "error":
            partial = websocket.receive_json()
        assert partial == {
            "type": "error",
            "message": "YarnGPT has insufficient credits to process this request.",
        }
        websocket.close()

    generate.assert_not_called()


def test_gemini_failure_does_not_attempt_tts(client, monkeypatch) -> None:
    token = _login(client)
    _install_asr(monkeypatch, [[(0, "question")]])
    synthesize = Mock(side_effect=AssertionError("TTS must not follow Gemini failure"))

    def fail_gemini(*args, **kwargs):
        raise GeminiServiceError("private provider details")

    monkeypatch.setattr(voice_api, "generate_medical_response", fail_gemini)
    monkeypatch.setattr(voice_api, "stream_tts_audio", synthesize)

    with client.websocket_connect("/ws/voice") as websocket:
        websocket.send_json({"type": "auth", "token": token})
        websocket.send_json({"type": "configure", "language": "yo"})
        websocket.receive_json()
        websocket.send_json({"type": "start_turn"})
        websocket.receive_json()
        websocket.receive_json()
        websocket.send_json({"type": "end_turn"})

        transcript = websocket.receive_json()
        while transcript.get("complete") is not True:
            transcript = websocket.receive_json()
        assert transcript["complete"] is True
        assert websocket.receive_json() == {
            "type": "error",
            "message": "The medical AI service is temporarily unavailable. Please try again.",
        }
        websocket.close()

    synthesize.assert_not_called()


def test_yarngpt_connection_failure_is_safely_reported(client, monkeypatch) -> None:
    token = _login(client)

    @asynccontextmanager
    async def failing_connect():
        raise YarnGPTServiceError(
            "YarnGPT speech recognition is temporarily unavailable."
        )
        yield  # pragma: no cover

    monkeypatch.setattr(voice_api, "connect_asr", failing_connect)
    monkeypatch.setattr(voice_api.yarngpt, "is_configured", lambda: True)

    with client.websocket_connect("/ws/voice") as websocket:
        websocket.send_json({"type": "auth", "token": token})
        websocket.send_json({"type": "configure", "language": "yo"})
        websocket.receive_json()
        websocket.send_json({"type": "start_turn"})
        assert websocket.receive_json() == {
            "type": "error",
            "message": "YarnGPT speech recognition is temporarily unavailable.",
        }
        websocket.close()


def test_tts_failure_does_not_send_audio_start(client, monkeypatch) -> None:
    token = _login(client)
    _install_asr(monkeypatch, [[(0, "question")]])
    monkeypatch.setattr(
        voice_api,
        "generate_medical_response",
        lambda *args, **kwargs: "medical response",
    )

    async def failing_tts(text: str, language: str):
        if False:
            yield 24_000, b"\x00\x00"
        raise YarnGPTServiceError("YarnGPT TTS failed safely.")

    monkeypatch.setattr(voice_api, "stream_tts_audio", failing_tts)

    with client.websocket_connect("/ws/voice") as websocket:
        websocket.send_json({"type": "auth", "token": token})
        websocket.send_json({"type": "configure", "language": "ha"})
        websocket.receive_json()
        websocket.send_json({"type": "start_turn"})
        websocket.receive_json()
        websocket.receive_json()
        websocket.send_json({"type": "end_turn"})

        seen_types = []
        while True:
            event = websocket.receive_json()
            seen_types.append(event["type"])
            if event["type"] == "error":
                assert event["message"] == "YarnGPT TTS failed safely."
                break
        assert "response_text" in seen_types
        assert "audio_start" not in seen_types
        websocket.close()


def test_client_disconnect_closes_yarngpt_asr_connection(client, monkeypatch) -> None:
    token = _login(client)
    closed = Event()
    connection = FakeASR()

    @asynccontextmanager
    async def fake_connect():
        try:
            yield connection
        finally:
            closed.set()

    monkeypatch.setattr(voice_api, "connect_asr", fake_connect)
    monkeypatch.setattr(voice_api.yarngpt, "is_configured", lambda: True)

    with client.websocket_connect("/ws/voice") as websocket:
        websocket.send_json({"type": "auth", "token": token})
        websocket.send_json({"type": "configure", "language": "ig"})
        websocket.receive_json()
        websocket.send_json({"type": "start_turn"})
        websocket.receive_json()
        websocket.receive_json()
        websocket.close()
        assert closed.wait(timeout=1)


def test_yarngpt_asr_connection_uses_bearer_auth_and_current_header_argument(
    monkeypatch,
) -> None:
    connection = FakeASR()
    captured = {}

    @asynccontextmanager
    async def fake_connect(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        yield connection

    monkeypatch.setattr(
        yarngpt,
        "settings",
        SimpleNamespace(
            yarngpt_api_key="server-secret",
            yarngpt_base_url="https://api.yarngpt.ai",
        ),
    )
    monkeypatch.setattr(yarngpt.websockets, "connect", fake_connect)

    async def exercise() -> None:
        async with yarngpt.connect_asr() as connected:
            assert connected is connection

    asyncio.run(exercise())
    assert captured["url"] == "wss://api.yarngpt.ai/api/v1/asr/stream"
    assert captured["additional_headers"] == {
        "Authorization": "Bearer server-secret"
    }
    assert captured["max_size"] == 65_536


def test_yarngpt_tts_rejects_a_truncated_content_length(monkeypatch) -> None:
    class FakeResponse:
        status_code = 200
        headers = {
            "content-type": "audio/l16; rate=22050; channels=1",
            "content-length": "8",
        }

        async def aiter_raw(self, chunk_size: int):
            yield b"\x00\x00\x00\x00"

    class FakeStream:
        async def __aenter__(self):
            return FakeResponse()

        async def __aexit__(self, *args):
            return None

    class FakeClient:
        def __init__(self, timeout: int) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        def stream(self, *args, **kwargs):
            return FakeStream()

    monkeypatch.setattr(
        yarngpt,
        "settings",
        SimpleNamespace(
            yarngpt_api_key="server-secret",
            yarngpt_base_url="https://api.yarngpt.ai",
            yarngpt_voice_yo="",
            yarngpt_voice_ha="",
            yarngpt_voice_ig="",
        ),
    )
    monkeypatch.setattr(yarngpt.httpx2, "AsyncClient", FakeClient)

    async def exercise() -> None:
        with pytest.raises(YarnGPTServiceError, match="truncated audio"):
            async for _ in yarngpt.stream_tts_audio("medical response", "yo"):
                pass

    asyncio.run(exercise())


def test_yarngpt_tts_stream_reads_rate_and_preserves_pcm_order(monkeypatch) -> None:
    class FakeResponse:
        status_code = 200
        headers = {
            "content-type": "audio/l16; rate=32000; channels=1",
            "content-length": "6",
        }

        async def aiter_raw(self, chunk_size: int):
            assert chunk_size == yarngpt.TTS_STREAM_CHUNK_BYTES
            for chunk in (b"\x10", b"\x00\x11", b"\x00\x12\x00"):
                yield chunk

    class FakeStream:
        async def __aenter__(self):
            return FakeResponse()

        async def __aexit__(self, *args):
            return None

    class FakeClient:
        def __init__(self, timeout: int) -> None:
            assert timeout == 60

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        def stream(self, method, url, json, headers):
            assert method == "POST"
            assert url == "https://api.yarngpt.ai/api/v1/streaming/conversation"
            assert json == {
                "text": "medical response",
                "output_format": "pcm",
            }
            assert headers == {"Authorization": "Bearer server-secret"}
            return FakeStream()

    monkeypatch.setattr(
        yarngpt,
        "settings",
        SimpleNamespace(
            yarngpt_api_key="server-secret",
            yarngpt_base_url="https://api.yarngpt.ai",
            yarngpt_voice_yo="",
            yarngpt_voice_ha="",
            yarngpt_voice_ig="",
        ),
    )
    monkeypatch.setattr(yarngpt.httpx2, "AsyncClient", FakeClient)

    async def exercise() -> list[tuple[int, bytes]]:
        return [chunk async for chunk in yarngpt.stream_tts_audio("medical response", "yo")]

    assert asyncio.run(exercise()) == [
        (32_000, b"\x10\x00"),
        (32_000, b"\x11\x00\x12\x00"),
    ]


def test_audio_pacer_uses_reported_message_and_playback_limits() -> None:
    class FakeConnection:
        def __init__(self) -> None:
            self.messages = []
            self.sent_at = []

        async def send(self, audio: bytes) -> None:
            self.messages.append(audio)
            self.sent_at.append(asyncio.get_running_loop().time())

    connection = FakeConnection()
    audio = b"\x00\x00" * 4_000

    limits = yarngpt.parse_asr_limits(
        {
            "type": "started",
            "limits": {
                "max_message_bytes": 4_000,
                "max_audio_speed": 0.5,
            },
        }
    )
    asyncio.run(yarngpt.AudioPacer(limits).send(connection, audio))

    assert [len(message) for message in connection.messages] == [4_000, 4_000]
    assert connection.sent_at[1] - connection.sent_at[0] >= 0.24
    assert max(map(len, connection.messages)) <= 65_536


def test_yarngpt_tts_rejects_an_empty_audio_response(monkeypatch) -> None:
    class FakeResponse:
        status_code = 200
        headers = {"content-type": "audio/l16; rate=22050; channels=1"}

        async def aiter_raw(self, chunk_size: int):
            if False:
                yield b""

    class FakeStream:
        async def __aenter__(self):
            return FakeResponse()

        async def __aexit__(self, *args):
            return None

    class FakeClient:
        def __init__(self, timeout: int) -> None:
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        def stream(self, *args, **kwargs):
            return FakeStream()

    monkeypatch.setattr(
        yarngpt,
        "settings",
        SimpleNamespace(
            yarngpt_api_key="server-secret",
            yarngpt_base_url="https://api.yarngpt.ai",
            yarngpt_voice_yo="",
            yarngpt_voice_ha="",
            yarngpt_voice_ig="",
        ),
    )
    monkeypatch.setattr(yarngpt.httpx2, "AsyncClient", FakeClient)

    async def exercise() -> None:
        with pytest.raises(YarnGPTServiceError, match="empty audio response"):
            async for _ in yarngpt.stream_tts_audio("medical response", "yo"):
                pass

    asyncio.run(exercise())


def test_yarngpt_tts_maps_json_error_code_without_exposing_provider_details() -> None:
    class FakeResponse:
        status_code = 402

        async def aread(self) -> bytes:
            return json.dumps(
                {
                    "error": {
                        "code": "SUBSCRIPTION_INACTIVE",
                        "message": "sensitive provider diagnostics",
                    }
                }
            ).encode()

    assert asyncio.run(yarngpt._http_error_message(FakeResponse())) == (
        "YarnGPT subscription is inactive. Check the provider account."
    )


def test_yarngpt_tts_rejects_text_over_documented_limit() -> None:
    with pytest.raises(YarnGPTServiceError, match="5,000-character"):
        yarngpt._tts_payload("x" * 5_001, "yo")


def test_yarngpt_provider_errors_are_sanitized() -> None:
    with pytest.raises(YarnGPTServiceError, match="insufficient credits"):
        yarngpt.parse_asr_message(
            json.dumps(
                {
                    "type": "error",
                    "error": {
                        "code": "QUOTA_EXCEEDED",
                        "message": "internal details",
                    },
                    "detail": "private provider response",
                }
            )
        )


@pytest.mark.parametrize(
    ("status_code", "code", "safe_message"),
    [
        (401, "INVALID_API_KEY", "YarnGPT authentication failed."),
        (402, "QUOTA_EXCEEDED", "YarnGPT has insufficient credits"),
        (402, "SUBSCRIPTION_INACTIVE", "subscription is inactive"),
        (402, "SPENDING_LIMIT_REACHED", "spending limit was reached"),
        (429, "RATE_LIMITED", "YarnGPT is rate limited"),
        (503, "SERVICE_UNAVAILABLE", "temporarily unavailable"),
    ],
)
def test_provider_error_categories_are_distinguished(
    status_code: int,
    code: str,
    safe_message: str,
) -> None:
    assert safe_message in yarngpt._safe_provider_message(status_code, code)
