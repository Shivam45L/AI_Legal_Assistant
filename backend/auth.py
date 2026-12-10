"""Password and cookie-session helpers for the Legal AI app."""

from datetime import datetime, timedelta, timezone
import hashlib
import re
import secrets

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from sqlalchemy import DateTime, ForeignKey, String, delete, select
from sqlalchemy.orm import Mapped, mapped_column

from . import rag_pipeline

SESSION_COOKIE_NAME = "lexai_session"
SESSION_MAX_AGE_SECONDS = 8 * 60 * 60
password_hasher = PasswordHasher()
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
USERNAME_PATTERN = re.compile(r"^[A-Za-z0-9_-]{3,32}$")


def normalize_identifier(value: str) -> str:
    identifier = value.strip()
    if not identifier:
        raise ValueError("Enter a username or email address.")
    if "@" in identifier:
        if len(identifier) > 254 or not EMAIL_PATTERN.fullmatch(identifier):
            raise ValueError("Enter a valid email address (maximum 254 characters).")
        return identifier.lower()
    if not USERNAME_PATTERN.fullmatch(identifier):
        raise ValueError("Username must be 3-32 characters using letters, numbers, hyphens, or underscores.")
    return identifier


class User(rag_pipeline.Base):
    __tablename__ = "users"

    identifier: Mapped[str] = mapped_column(String(254), primary_key=True)
    password_hash: Mapped[str] = mapped_column(String(512), nullable=False)


class UserSession(rag_pipeline.Base):
    __tablename__ = "user_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    identifier: Mapped[str] = mapped_column(
        ForeignKey("users.identifier", ondelete="CASCADE"), index=True, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)


def create_auth_tables() -> None:
    User.__table__.create(rag_pipeline.engine, checkfirst=True)
    UserSession.__table__.create(rag_pipeline.engine, checkfirst=True)


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return password_hasher.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def hash_session_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_session(identifier: str) -> tuple[str, datetime]:
    token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(seconds=SESSION_MAX_AGE_SECONDS)
    with rag_pipeline.SessionLocal() as db:
        db.add(UserSession(
            token_hash=hash_session_token(token),
            identifier=identifier,
            expires_at=expires_at,
        ))
        db.commit()
    return token, expires_at


def get_session_identifier(token: str | None) -> str | None:
    if not token:
        return None
    with rag_pipeline.SessionLocal() as db:
        session = db.scalar(select(UserSession).where(
            UserSession.token_hash == hash_session_token(token),
            UserSession.expires_at > datetime.now(timezone.utc),
        ))
        return session.identifier if session else None


def delete_session(token: str | None) -> None:
    if not token:
        return
    with rag_pipeline.SessionLocal() as db:
        db.execute(delete(UserSession).where(UserSession.token_hash == hash_session_token(token)))
        db.commit()

