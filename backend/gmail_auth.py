"""Google OAuth for a separately connected Gmail account."""

import base64
import hashlib
import json
import os
import secrets
from urllib.parse import urlencode, urlsplit

import httpx
from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from . import rag_pipeline

TOKEN_URL = "https://oauth2.googleapis.com/token"
MCP_URL = "https://gmailmcp.googleapis.com/mcp/v1"
SCOPE = "https://www.googleapis.com/auth/gmail.send"
STATE_COOKIE = "jurisai_gmail_oauth"


class GmailConnection(rag_pipeline.Base):
    __tablename__ = "gmail_connections"

    identifier: Mapped[str] = mapped_column(String(254), primary_key=True)
    encrypted_token: Mapped[str] = mapped_column(Text, nullable=False)


def settings() -> tuple[str, str, str, Fernet]:
    client_id = os.getenv("GMAIL_MCP_OAUTH_CLIENT_ID") or os.getenv("GOOGLE_GMAIL_CLIENT_ID", "")
    secret = os.getenv("GMAIL_MCP_OAUTH_CLIENT_SECRET") or os.getenv("GOOGLE_GMAIL_CLIENT_SECRET", "")
    redirect = os.getenv("GOOGLE_GMAIL_REDIRECT_URI", "")
    key = os.getenv("GMAIL_TOKEN_ENCRYPTION_KEY", "")
    if not all((client_id, secret, redirect, key)):
        raise RuntimeError("Gmail OAuth is not configured.")
    url = urlsplit(redirect)
    if (url.path != "/gmail/callback" or not url.netloc or url.query or url.fragment
            or url.username or url.password
            or (url.scheme != "https" and not (
                url.scheme == "http" and url.hostname in {"127.0.0.1", "localhost"}
            ))):
        raise ValueError("Invalid Gmail OAuth callback URL.")
    if os.getenv("GMAIL_MCP_URL", MCP_URL) != MCP_URL:
        raise ValueError("Gmail MCP URL must be the official Google endpoint.")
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
        "include_granted_scopes": "false",
        "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
    })
    return "https://accounts.google.com/o/oauth2/v2/auth?" + query, seal({
        "state": state, "verifier": verifier, "identifier": identifier,
    })


def check_token_scope(payload: dict, *, expected_if_omitted: bool = False) -> None:
    scope = payload.get("scope")
    if scope is None and expected_if_omitted:
        return
    if not isinstance(scope, str) or set(scope.split()) != {SCOPE}:
        raise ValueError("Google did not grant send-only Gmail access. Connect again.")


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
        payload = response.json()
        # Google may omit scope when it matches the requested scope.
        check_token_scope(payload, expected_if_omitted=True)
        token = payload.get("refresh_token")
    if not token:
        raise ValueError("Google did not return offline access. Reconnect with consent.")
    with rag_pipeline.SessionLocal() as db:
        connection = db.get(GmailConnection, identifier)
        if connection:
            connection.encrypted_token = seal({"refresh_token": token, "scope": SCOPE})
        else:
            db.add(GmailConnection(identifier=identifier, encrypted_token=seal({"refresh_token": token, "scope": SCOPE})))
        db.commit()


def connected(identifier: str) -> bool:
    with rag_pipeline.SessionLocal() as db:
        connection = db.get(GmailConnection, identifier)
        if not connection:
            return False
        try:
            return unseal(connection.encrypted_token).get("scope") == SCOPE
        except ValueError:
            return False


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
        stored = unseal(connection.encrypted_token)
        if stored.get("scope") != SCOPE or not stored.get("refresh_token"):
            raise ValueError("Reconnect Gmail to grant send-only access.")
        refresh = stored["refresh_token"]
    client_id, secret, _, _ = settings()
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(TOKEN_URL, data={
            "client_id": client_id, "client_secret": secret,
            "refresh_token": refresh, "grant_type": "refresh_token",
        })
        if response.is_error:
            try:
                error = response.json().get("error")
            except ValueError:
                error = None
            if error == "invalid_grant":
                # Do not delete a newer connection created while this refresh was in flight.
                with rag_pipeline.SessionLocal() as db:
                    connection = db.get(GmailConnection, identifier)
                    if connection and unseal(connection.encrypted_token).get("refresh_token") == refresh:
                        db.delete(connection)
                        db.commit()
                raise ValueError("Google authorization expired or was revoked. Reconnect Gmail.")
            raise ValueError("Google token refresh is temporarily unavailable. Try again.")
        payload = response.json()
        check_token_scope(payload, expected_if_omitted=True)
        token = payload.get("access_token")
        if not token:
            raise ValueError("Google did not return an access token. Try again.")
        return token
