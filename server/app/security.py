"""Password hashing, JWTs, refresh-token rotation and password-reset tokens."""

import hashlib
import hmac
import secrets
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
from app.models import PasswordReset, RefreshToken, User

ALGORITHM = "HS256"  # pinned: tokens with any other "alg" are rejected
TokenType = Literal["access", "refresh"]

_hasher = PasswordHasher()  # argon2id with library-recommended parameters
# Verified when the email is unknown, so "no such user" takes as long as "wrong password".
_DUMMY_HASH = _hasher.hash("grillme-dummy-password")


class AuthError(Exception):
    """Raised for any invalid, expired or reused credential."""


# --- passwords -------------------------------------------------------------------------


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    """Constant-ish time check. Pass `None` for unknown users to burn the same time."""
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerificationError, InvalidHashError):
        return False


# --- JWTs ------------------------------------------------------------------------------


@dataclass(frozen=True)
class TokenClaims:
    sub: uuid.UUID
    type: TokenType
    jti: uuid.UUID
    exp: datetime


def _now() -> datetime:
    return datetime.now(UTC)


def create_token(user_id: uuid.UUID, token_type: TokenType) -> TokenClaims:
    settings = get_settings()
    ttl = (
        timedelta(minutes=settings.access_token_minutes)
        if token_type == "access"
        else timedelta(days=settings.refresh_token_days)
    )
    return TokenClaims(sub=user_id, type=token_type, jti=uuid.uuid4(), exp=_now() + ttl)


def encode_token(claims: TokenClaims) -> str:
    payload = {
        "sub": str(claims.sub),
        "type": claims.type,
        "jti": str(claims.jti),
        "exp": claims.exp,
        "iat": _now(),
    }
    return jwt.encode(payload, get_settings().jwt_secret, algorithm=ALGORITHM)


def decode_token(token: str, expected_type: TokenType) -> TokenClaims:
    try:
        payload = jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=[ALGORITHM],
            options={"require": ["sub", "type", "jti", "exp"]},
        )
        claims = TokenClaims(
            sub=uuid.UUID(payload["sub"]),
            type=payload["type"],
            jti=uuid.UUID(payload["jti"]),
            exp=datetime.fromtimestamp(payload["exp"], UTC),
        )
    except (jwt.PyJWTError, ValueError, KeyError, TypeError) as exc:
        raise AuthError("invalid token") from exc
    if claims.type != expected_type:
        raise AuthError("wrong token type")
    return claims


# --- refresh tokens (single-use rotation with reuse detection) ---------------------------


@dataclass(frozen=True)
class TokenPair:
    access_token: str
    refresh_token: str


async def issue_token_pair(db: AsyncSession, user_id: uuid.UUID) -> TokenPair:
    """Create an access token and a refresh token; the refresh jti is stored in the DB."""
    access = create_token(user_id, "access")
    refresh = create_token(user_id, "refresh")
    db.add(RefreshToken(jti=refresh.jti, user_id=user_id, expires_at=refresh.exp))
    await db.flush()
    return TokenPair(encode_token(access), encode_token(refresh))


async def revoke_all_refresh_tokens(db: AsyncSession, user_id: uuid.UUID) -> None:
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )


async def rotate_refresh_token(db: AsyncSession, token: str) -> tuple[User, TokenPair]:
    """Exchange a refresh token for a new pair. Each refresh token works exactly once.

    Presenting an already-revoked token means it was stolen or replayed, so every session
    of that user is revoked (the attacker and the real user both have to log in again).
    The caller must commit even when AuthError is raised, so the revocation is saved.
    """
    claims = decode_token(token, "refresh")
    row = await db.scalar(
        select(RefreshToken).where(RefreshToken.jti == claims.jti).with_for_update()
    )
    if row is None:
        raise AuthError("unknown refresh token")
    if row.revoked_at is not None:
        await revoke_all_refresh_tokens(db, row.user_id)
        raise AuthError("refresh token reuse detected")
    if row.expires_at <= _now():
        raise AuthError("refresh token expired")
    user = await db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise AuthError("inactive user")
    row.revoked_at = _now()
    return user, await issue_token_pair(db, user.id)


async def revoke_refresh_token(db: AsyncSession, token: str) -> None:
    """Logout: revoke this refresh token. Invalid tokens are ignored (logout is idempotent)."""
    try:
        claims = decode_token(token, "refresh")
    except AuthError:
        return
    await db.execute(
        update(RefreshToken)
        .where(RefreshToken.jti == claims.jti, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=_now())
    )


# --- password reset tokens ---------------------------------------------------------------


def _hash_reset_token(token: str) -> str:
    # Only the hash is stored, so a DB leak doesn't leak usable reset links.
    return hashlib.sha256(token.encode()).hexdigest()


async def create_password_reset(db: AsyncSession, user_id: uuid.UUID) -> str:
    token = secrets.token_urlsafe(32)
    minutes = get_settings().password_reset_minutes
    db.add(
        PasswordReset(
            user_id=user_id,
            token_hash=_hash_reset_token(token),
            expires_at=_now() + timedelta(minutes=minutes),
        )
    )
    await db.flush()
    return token


async def consume_password_reset(db: AsyncSession, token: str) -> uuid.UUID:
    """Mark the token used and return its user id. Single use, expires after 30 min."""
    token_hash = _hash_reset_token(token)
    row = await db.scalar(
        select(PasswordReset).where(PasswordReset.token_hash == token_hash).with_for_update()
    )
    if (
        row is None
        or not hmac.compare_digest(row.token_hash, token_hash)
        or row.used_at is not None
        or row.expires_at <= _now()
    ):
        raise AuthError("invalid or expired reset token")
    row.used_at = _now()
    return row.user_id


# --- shareable report links ----------------------------------------------------------------

SHARE_LINK_DAYS = 7


def create_share_token(session_id: uuid.UUID) -> tuple[str, datetime]:
    """A signed, expiring, read-only link token for one finished interview report.
    Stateless: nothing is stored; deleting the interview makes the link stop working."""
    expires = _now() + timedelta(days=SHARE_LINK_DAYS)
    payload = {"sub": str(session_id), "type": "share", "exp": expires, "iat": _now()}
    return jwt.encode(payload, get_settings().jwt_secret, algorithm=ALGORITHM), expires


def decode_share_token(token: str) -> uuid.UUID:
    try:
        payload = jwt.decode(
            token,
            get_settings().jwt_secret,
            algorithms=[ALGORITHM],
            options={"require": ["sub", "type", "exp"]},
        )
        if payload["type"] != "share":
            raise AuthError("wrong token type")
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, ValueError, KeyError, TypeError) as exc:
        raise AuthError("invalid share link") from exc
