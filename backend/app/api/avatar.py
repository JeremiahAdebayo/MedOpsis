import asyncio
import logging
import re
from datetime import timedelta
from uuid import uuid4

import aiohttp
from fastapi import APIRouter, Depends, HTTPException, Response, status
from livekit import api
from livekit.api.twirp_client import TwirpError

from app.api.dependencies import get_current_user
from app.config import settings
from app.models import User
from app.schemas.avatar import AvatarSessionResponse

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/avatar", tags=["AI avatar"])
AGENT_NAME = "medopsis-avatar"


def _livekit_client() -> api.LiveKitAPI:
    if not all(
        (settings.livekit_url, settings.livekit_api_key, settings.livekit_api_secret)
    ):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI avatar calling is not configured.",
        )
    return api.LiveKitAPI(
        url=settings.livekit_url,
        api_key=settings.livekit_api_key,
        api_secret=settings.livekit_api_secret,
    )


@router.post("/session", response_model=AvatarSessionResponse)
async def create_avatar_session(
    current_user: User = Depends(get_current_user),
) -> AvatarSessionResponse:
    livekit = _livekit_client()
    room_name = f"medopsis-u{current_user.id}-{uuid4().hex}"
    room_created = False

    try:
        await livekit.room.create_room(
            api.CreateRoomRequest(name=room_name, empty_timeout=60)
        )
        room_created = True
        participant_token = (
            api.AccessToken(settings.livekit_api_key, settings.livekit_api_secret)
            .with_identity(f"user-{current_user.id}")
            .with_name("MedOpsis participant")
            .with_ttl(timedelta(minutes=10))
            .with_grants(
                api.VideoGrants(
                    room_join=True,
                    room=room_name,
                    can_publish=True,
                    can_subscribe=True,
                )
            )
            .to_jwt()
        )
        await livekit.agent_dispatch.create_dispatch(
            api.CreateAgentDispatchRequest(agent_name=AGENT_NAME, room=room_name)
        )
    except (
        TwirpError,
        aiohttp.ClientError,
        TimeoutError,
        asyncio.TimeoutError,
    ) as exc:
        logger.warning("LiveKit avatar session setup failed: %s", type(exc).__name__)
        if room_created:
            try:
                await livekit.room.delete_room(api.DeleteRoomRequest(room=room_name))
            except (
                TwirpError,
                aiohttp.ClientError,
                TimeoutError,
                asyncio.TimeoutError,
            ) as cleanup_exc:
                logger.warning(
                    "LiveKit room cleanup failed: %s",
                    type(cleanup_exc).__name__,
                )
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not start the AI avatar session. Please try again.",
        ) from exc
    finally:
        await livekit.aclose()

    return AvatarSessionResponse(
        server_url=settings.livekit_url,
        room_name=room_name,
        participant_token=participant_token,
    )


@router.delete("/session/{room_name}", status_code=status.HTTP_204_NO_CONTENT)
async def end_avatar_session(
    room_name: str,
    current_user: User = Depends(get_current_user),
) -> Response:
    expected_room = rf"medopsis-u{current_user.id}-[0-9a-f]{{32}}"
    if re.fullmatch(expected_room, room_name) is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Avatar session not found.",
        )

    livekit = _livekit_client()
    try:
        await livekit.room.delete_room(api.DeleteRoomRequest(room=room_name))
    except (
        TwirpError,
        aiohttp.ClientError,
        TimeoutError,
        asyncio.TimeoutError,
    ) as exc:
        logger.warning("LiveKit avatar room close failed: %s", type(exc).__name__)
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Could not close the AI avatar session cleanly.",
        ) from exc
    finally:
        await livekit.aclose()

    return Response(status_code=status.HTTP_204_NO_CONTENT)
