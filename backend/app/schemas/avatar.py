from pydantic import BaseModel


class AvatarSessionResponse(BaseModel):
    server_url: str
    room_name: str
    participant_token: str
