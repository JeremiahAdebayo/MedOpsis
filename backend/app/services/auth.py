from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from pwdlib import PasswordHash

from app.config import settings

password_hash = PasswordHash.recommended()
ACCESS_TOKEN_EXPIRE_MINUTES = 60
ALGORITHM = "HS256"


def validate_secret_key() -> None:
    if len(settings.secret_key) < 32 or settings.secret_key.startswith("replace-"):
        raise RuntimeError(
            "Set SECRET_KEY to a unique random value of at least 32 characters."
        )


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    return password_hash.verify(password, hashed_password)


def create_access_token(subject: str) -> str:
    validate_secret_key()

    expires_at = datetime.now(timezone.utc) + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {"sub": subject, "exp": expires_at}
    return jwt.encode(payload, settings.secret_key, algorithm=ALGORITHM)


def decode_access_token(token: str) -> dict[str, Any]:
    validate_secret_key()

    return jwt.decode(token, settings.secret_key, algorithms=[ALGORITHM])
