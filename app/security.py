import os
import secrets
from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash


def resolve_secret_key(configured_secret: str | None, app_env: str) -> str:
    """Require a persistent, non-placeholder secret in production."""
    environment = app_env.strip().lower()
    if environment in {"production", "prod"}:
        if (
            not configured_secret
            or len(configured_secret) < 32
            or configured_secret.lower().startswith("replace-with-")
        ):
            raise RuntimeError(
                "Production requires SECRET_KEY to be a unique random value of at least 32 characters."
            )
        return configured_secret
    return configured_secret or secrets.token_urlsafe(48)


APP_ENV = os.getenv("APP_ENV", "development").strip().lower()
SECRET_KEY = resolve_secret_key(os.getenv("SECRET_KEY"), APP_ENV)
ALGORITHM = "HS256"
ACCESS_TOKEN_MINUTES = 30
password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, stored_hash: str) -> bool:
    return password_hash.verify(password, stored_hash)


def create_access_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(minutes=ACCESS_TOKEN_MINUTES),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)
