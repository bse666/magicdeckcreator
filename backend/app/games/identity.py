"""Signed player cookies: one cookie per game holds the player's id and an HMAC."""

import hashlib
import hmac
import secrets
import uuid

COOKIE_PREFIX = "mdc_game_"
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O, 1/I
CODE_LENGTH = 6


def new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_LENGTH))


def normalize_code(code: str) -> str:
    return "".join(ch for ch in code.upper() if ch in CODE_ALPHABET)[:CODE_LENGTH]


def cookie_name(game_id: uuid.UUID) -> str:
    return f"{COOKIE_PREFIX}{game_id.hex}"


def _signature(secret: str, game_id: uuid.UUID, player_id: uuid.UUID) -> str:
    message = f"{game_id.hex}:{player_id.hex}".encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


def sign(secret: str, game_id: uuid.UUID, player_id: uuid.UUID) -> str:
    return f"{player_id.hex}.{_signature(secret, game_id, player_id)}"


def verify(secret: str, game_id: uuid.UUID, value: str | None) -> uuid.UUID | None:
    """Return the player id from a cookie value, or None if missing or tampered with."""
    if not value or "." not in value:
        return None
    raw_id, signature = value.split(".", 1)
    try:
        player_id = uuid.UUID(hex=raw_id)
    except ValueError:
        return None
    if not hmac.compare_digest(signature, _signature(secret, game_id, player_id)):
        return None
    return player_id
