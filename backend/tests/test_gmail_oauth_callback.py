import os
import unittest
from urllib.parse import parse_qs, urlsplit
from unittest.mock import MagicMock, patch

import httpx
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool


class GmailOAuthCallbackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost/test")
        os.environ.setdefault("GROQ_API_KEY", "test-key")
        with patch("chromadb.PersistentClient", return_value=MagicMock()):
            from backend import main
        cls.main, cls.auth = main, main.gmail_auth

    def setUp(self):
        env = patch.dict(os.environ, {
            "GMAIL_MCP_OAUTH_CLIENT_ID": "test-client",
            "GMAIL_MCP_OAUTH_CLIENT_SECRET": "test-secret",
            "GMAIL_MCP_URL": self.auth.MCP_URL,
            "GOOGLE_GMAIL_REDIRECT_URI": "http://127.0.0.1:8000/gmail/callback",
            "GMAIL_TOKEN_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        })
        env.start()
        self.addCleanup(env.stop)
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        self.addCleanup(engine.dispose)
        self.auth.GmailOAuthState.__table__.create(engine)
        self.auth.GmailConnection.__table__.create(engine)
        self.sessions = sessionmaker(engine)
        patches = [
            patch.object(self.auth.rag_pipeline, "SessionLocal", self.sessions),
            patch.object(self.main, "COOKIE_SECURE", False),
            patch.object(self.main.auth, "get_session_identifier",
                         side_effect=lambda token: {"session-a": "alice", "session-b": "alice"}.get(token)),
        ]
        for item in patches:
            item.start()
            self.addCleanup(item.stop)
        self.client = TestClient(self.main.app, follow_redirects=False)
        self.addCleanup(self.client.close)
        self.client.cookies.set(self.main.auth.SESSION_COOKIE_NAME, "session-a")

    def begin(self):
        response = self.client.get("/gmail/connect")
        self.assertEqual(response.status_code, 303)
        state = parse_qs(urlsplit(response.headers["location"]).query)["state"][0]
        return state, response.cookies[self.auth.STATE_COOKIE]

    def test_callback_persists_encrypted_token_and_rejects_replay(self):
        state, cookie = self.begin()
        requests = []
        def respond(request):
            requests.append(request)
            return httpx.Response(200, json={"refresh_token": "test-refresh", "scope": self.auth.SCOPE})
        client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
        with patch.object(self.auth.httpx, "AsyncClient", return_value=client):
            response = self.client.get("/gmail/callback", params={"code": "test-code", "state": state})
            self.assertIn("gmail=connected", response.headers["location"])
            self.client.cookies.set(self.auth.STATE_COOKIE, cookie)
            replay = self.client.get("/gmail/callback", params={"code": "test-code", "state": state})
            self.assertIn("gmail=error", replay.headers["location"])
        self.assertEqual(len(requests), 1)
        with self.sessions() as db:
            connection = db.get(self.auth.GmailConnection, "alice")
            self.assertIsNotNone(connection)
            self.assertNotIn("test-refresh", connection.encrypted_token)
            self.assertTrue(self.auth.unseal(connection.encrypted_token)["identifier"] == "alice")

    def test_callback_rejects_different_login_session(self):
        state, cookie = self.begin()
        self.client.cookies.set(self.main.auth.SESSION_COOKIE_NAME, "session-b")
        self.client.cookies.set(self.auth.STATE_COOKIE, cookie)
        with patch.object(self.auth.httpx, "AsyncClient") as google:
            response = self.client.get("/gmail/callback", params={"code": "test-code", "state": state})
        self.assertIn("gmail=error", response.headers["location"])
        google.assert_not_called()

    def test_denied_and_invalid_state_never_exchange_code(self):
        state, cookie = self.begin()
        with patch.object(self.auth.httpx, "AsyncClient") as google:
            response = self.client.get("/gmail/callback", params={"error": "access_denied", "state": state})
            self.assertIn("gmail=error", response.headers["location"])
            self.client.cookies.set(self.auth.STATE_COOKIE, cookie)
            response = self.client.get("/gmail/callback", params={"code": "test-code", "state": "wrong"})
            self.assertIn("gmail=error", response.headers["location"])
        google.assert_not_called()

    def test_google_failure_does_not_create_connection(self):
        state, _ = self.begin()
        client = httpx.AsyncClient(transport=httpx.MockTransport(
            lambda request: httpx.Response(400, json={"error": "invalid_grant"})
        ))
        with patch.object(self.auth.httpx, "AsyncClient", return_value=client):
            response = self.client.get("/gmail/callback", params={"code": "test-code", "state": state})
        self.assertIn("gmail=error", response.headers["location"])
        with self.sessions() as db:
            self.assertIsNone(db.get(self.auth.GmailConnection, "alice"))
