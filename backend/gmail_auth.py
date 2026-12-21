"""Google OAuth for a separately connected Gmail account."""

import base64
import hashlib
import json
import os
import secrets
from urllib.parse import urlencode

import httpx
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from . import rag_pipeline

TOKEN_URL = "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/gmail.send"
STATE_COOKIE = "jurisai_gmail_oauth"


class GmailConnection(rag_pipeline.Base):
    __tablename__ = "gmail_connections"

    identifier: Mapped[str] = mapped_column(String(254), primary_key=True)
    encrypted_token: Mapped[str] = mapped_column(Text, nullable=False)


def settings() -> tuple[str, str, str, Fernet]:
    client_id = os.getenv("GOOGLE_GMAIL_CLIENT_ID", "")
    secret = os.getenv("GOOGLE_GMAIL_CLIENT_SECRET", "")
    redirect = os.getenv("GOOGLE_GMAIL_REDIRECT_URI", "")
    key = os.getenv("GMAIL_TOKEN_ENCRYPTION_KEY", "")
    if not all((client_id, secret, redirect, key)):
        raise RuntimeError("Gmail OAuth is not configured.")
    return client_id, secret, redirect, Fernet(key.encode())


def seal(value: dict) -> str:
    return settings()[3].encrypt(json.dumps(value).encode()).decode()


def unseal(value: str, ttl: int | None = None) -> dict:
    try:
        return json.loads(settings()[3].decrypt(value.encode(), ttl=ttl))
    except (InvalidToken, ValueError) as exc:
        raise ValueError("Gmail authorization expired. Connect again.") from exc


def authorization_url(identifier: str) -> tuple[str, str]:
    client_id, _, redirect, _ = settings()
    state = secrets.token_urlsafe(32)
    verifier = secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    query = urlencode({
        "client_id": client_id, "redirect_uri": redirect, "response_type": "code",
        "scope": SCOPE, "access_type": "offline", "prompt": "consent",
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
    })
    return "https://accounts.google.com/o/oauth2/v2/auth?" + query, seal({
        "state": state, "verifier": verifier, "identifier": identifier,
    })


async def exchange_code(code: str, state: str, cookie: str, identifier: str) -> None:
    pending = unseal(cookie, ttl=600)
    if pending["identifier"] != identifier or not secrets.compare_digest(pending["state"], state):
        raise ValueError("Invalid Gmail authorization state.")
    client_id, secret, redirect, _ = settings()
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(TOKEN_URL, data={
            "code": code, "client_id": client_id, "client_secret": secret,
            "redirect_uri": redirect, "grant_type": "authorization_code",
            "code_verifier": pending["verifier"],
        })
        response.raise_for_status()
        token = response.json().get("refresh_token")
    if not token:
        raise ValueError("Google did not return offline access. Reconnect with consent.")
    with rag_pipeline.SessionLocal() as db:
        connection = db.get(GmailConnection, identifier)
        if connection:
            connection.encrypted_token = seal({"refresh_token": token})
        else:
            db.add(GmailConnection(identifier=identifier, encrypted_token=seal({"refresh_token": token})))
        db.commit()


def connected(identifier: str) -> bool:
    with rag_pipeline.SessionLocal() as db:
        return db.get(GmailConnection, identifier) is not None


def disconnect(identifier: str) -> None:
    with rag_pipeline.SessionLocal() as db:
        connection = db.get(GmailConnection, identifier)
        if connection:
            db.delete(connection)
            db.commit()


async def access_token(identifier: str) -> str:
    with rag_pipeline.SessionLocal() as db:
        connection = db.get(GmailConnection, identifier)
        if not connection:
            raise ValueError("Connect Gmail first.")
        refresh = unseal(connection.encrypted_token)["refresh_token"]
    client_id, secret, _, _ = settings()
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(TOKEN_URL, data={
            "client_id": client_id, "client_secret": secret,
            "refresh_token": refresh, "grant_type": "refresh_token",
        })
        if response.is_error:
            raise ValueError("Google authorization expired or was revoked. Reconnect Gmail.")
        return response.json()["access_token"]
