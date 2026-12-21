import os
import unittest
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

import httpx
from cryptography.fernet import Fernet


class GmailOAuthTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost/test")
        os.environ.setdefault("GROQ_API_KEY", "test-key")
        with patch("chromadb.PersistentClient", return_value=MagicMock()):
            from backend import gmail_auth
        cls.auth = gmail_auth

    def setUp(self):
        env = patch.dict(os.environ, {
            "GMAIL_MCP_OAUTH_CLIENT_ID": "client",
            "GMAIL_MCP_OAUTH_CLIENT_SECRET": "secret",
            "GMAIL_MCP_URL": self.auth.MCP_URL,
            "GOOGLE_GMAIL_REDIRECT_URI": "http://127.0.0.1:8000/gmail/callback",
            "GMAIL_TOKEN_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        })
        env.start()
        self.addCleanup(env.stop)

    def test_authorization_requests_only_send_scope(self):
        url, cookie = self.auth.authorization_url("alice")
        query = parse_qs(urlsplit(url).query)
        self.assertEqual(query["scope"], [self.auth.SCOPE])
        self.assertEqual(query["access_type"], ["offline"])
        self.assertEqual(query["redirect_uri"], ["http://127.0.0.1:8000/gmail/callback"])
        self.assertEqual(query["code_challenge_method"], ["S256"])
        self.assertEqual(self.auth.unseal(cookie, ttl=600)["identifier"], "alice")

    def test_rejects_broader_scopes(self):
        with self.assertRaises(ValueError):
            self.auth.check_token_scope({"scope": self.auth.SCOPE + " https://www.googleapis.com/auth/gmail.readonly"})

    def test_rejects_non_google_endpoint(self):
        with patch.dict(os.environ, {"GMAIL_MCP_URL": "https://example.com"}):
            with self.assertRaises(ValueError):
                self.auth.settings()

    async def test_refresh_uses_encrypted_user_connection(self):
        db = MagicMock()
        db.get.return_value.encrypted_token = self.auth.seal({
            "refresh_token": "refresh", "scope": self.auth.SCOPE, "identifier": "alice",
        })
        def handler(request):
            self.assertIn(b"refresh_token=refresh", request.content)
            return httpx.Response(200, json={"access_token": "access", "scope": self.auth.SCOPE})
        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        with patch.object(self.auth.rag_pipeline, "SessionLocal") as session, \
                patch.object(self.auth.httpx, "AsyncClient", return_value=client):
            session.return_value.__enter__.return_value = db
            self.assertEqual(await self.auth.access_token("alice"), "access")
        db.get.assert_called_once_with(self.auth.GmailConnection, "alice")

    async def test_revoked_refresh_removes_connection(self):
        db = MagicMock()
        db.get.return_value.encrypted_token = self.auth.seal({
            "refresh_token": "refresh", "scope": self.auth.SCOPE, "identifier": "alice",
        })
        client = httpx.AsyncClient(transport=httpx.MockTransport(
            lambda request: httpx.Response(400, json={"error": "invalid_grant"})
        ))
        with patch.object(self.auth.rag_pipeline, "SessionLocal") as session, \
                patch.object(self.auth.httpx, "AsyncClient", return_value=client):
            session.return_value.__enter__.return_value = db
            with self.assertRaisesRegex(ValueError, "Reconnect"):
                await self.auth.access_token("alice")
        db.delete.assert_called_once()
