import re
from types import SimpleNamespace

import jwt
from fastapi.testclient import TestClient
from livekit.api.twirp_client import TwirpError

from app.api import avatar


class FakeRoomService:
    def __init__(self) -> None:
        self.created = []
        self.deleted = []

    async def create_room(self, request):
        self.created.append(request)

    async def delete_room(self, request):
        self.deleted.append(request)


class FakeAgentDispatchService:
    def __init__(self) -> None:
        self.requests = []
        self.error = None

    async def create_dispatch(self, request):
        self.requests.append(request)
        if self.error is not None:
            raise self.error


class FakeLiveKitAPI:
    instances = []

    def __init__(self, **kwargs) -> None:
        self.configuration = kwargs
        self.room = FakeRoomService()
        self.agent_dispatch = FakeAgentDispatchService()
        self.closed = False
        self.instances.append(self)

    async def aclose(self) -> None:
        self.closed = True


def _login(client: TestClient, email: str) -> dict[str, str]:
    client.post(
        "/api/auth/signup",
        json={"full_name": "Avatar User", "email": email, "password": "secure-password"},
    )
    login_response = client.post(
        "/api/auth/login",
        json={"email": email, "password": "secure-password"},
    )
    return {"Authorization": f"Bearer {login_response.json()['access_token']}"}


def _configure_livekit(monkeypatch) -> None:
    FakeLiveKitAPI.instances.clear()
    monkeypatch.setattr(
        avatar,
        "settings",
        SimpleNamespace(
            livekit_url="wss://medopsis-test.livekit.cloud",
            livekit_api_key="LK_test_key",
            livekit_api_secret="test-livekit-secret-for-unit-tests-012345",
        ),
    )
    monkeypatch.setattr(avatar.api, "LiveKitAPI", FakeLiveKitAPI)


def test_avatar_session_requires_authentication(client: TestClient) -> None:
    response = client.post("/api/avatar/session")

    assert response.status_code == 401


def test_avatar_session_reports_missing_livekit_configuration(
    client: TestClient,
    monkeypatch,
) -> None:
    monkeypatch.setattr(
        avatar,
        "settings",
        SimpleNamespace(
            livekit_url="",
            livekit_api_key="",
            livekit_api_secret="",
        ),
    )
    headers = _login(client, "unconfigured@example.com")

    response = client.post("/api/avatar/session", headers=headers)

    assert response.status_code == 503


def test_avatar_session_scopes_token_and_dispatches_named_worker(
    client: TestClient,
    monkeypatch,
) -> None:
    _configure_livekit(monkeypatch)
    headers = _login(client, "avatar@example.com")

    response = client.post("/api/avatar/session", headers=headers)

    assert response.status_code == 200
    data = response.json()
    assert re.fullmatch(r"medopsis-u\d+-[0-9a-f]{32}", data["room_name"])
    assert data["server_url"] == "wss://medopsis-test.livekit.cloud"
    claims = jwt.decode(
        data["participant_token"],
        options={"verify_signature": False},
    )
    assert claims["sub"] == "user-1"
    assert claims["video"]["room"] == data["room_name"]
    assert claims["video"]["roomJoin"] is True

    livekit = FakeLiveKitAPI.instances[0]
    assert livekit.room.created[0].name == data["room_name"]
    assert livekit.agent_dispatch.requests[0].agent_name == avatar.AGENT_NAME
    assert livekit.agent_dispatch.requests[0].room == data["room_name"]
    assert livekit.closed


def test_avatar_session_cleans_up_room_if_agent_dispatch_fails(
    client: TestClient,
    monkeypatch,
) -> None:
    _configure_livekit(monkeypatch)
    failing_instance = FakeLiveKitAPI()
    failing_instance.agent_dispatch.error = TwirpError(
        "unavailable",
        "dispatch unavailable",
        status=503,
    )
    # Use the failing instance for the API client created by the route.
    monkeypatch.setattr(
        avatar.api,
        "LiveKitAPI",
        lambda **kwargs: failing_instance,
    )
    headers = _login(client, "dispatch@example.com")

    response = client.post("/api/avatar/session", headers=headers)

    assert response.status_code == 502
    assert len(failing_instance.room.created) == 1
    assert len(failing_instance.room.deleted) == 1
    assert failing_instance.closed


def test_user_cannot_end_another_users_avatar_room(
    client: TestClient,
    monkeypatch,
) -> None:
    _configure_livekit(monkeypatch)
    headers = _login(client, "owner@example.com")

    response = client.delete(
        "/api/avatar/session/medopsis-u999-0123456789abcdef0123456789abcdef",
        headers=headers,
    )

    assert response.status_code == 404
    assert FakeLiveKitAPI.instances == []
