import os
import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import MagicMock, patch
from urllib.parse import parse_qs, urlsplit

import httpx
from cryptography.fernet import Fernet


class GmailTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost/test")
        os.environ.setdefault("GROQ_API_KEY", "test-key")
        chroma = patch("chromadb.PersistentClient", return_value=MagicMock())
        chroma.start()
        cls.addClassCleanup(chroma.stop)
        from backend import gmail_auth, gmail_service
        cls.auth = gmail_auth
        cls.service = gmail_service

    def setUp(self):
        settings = patch.dict(os.environ, {
            "GOOGLE_GMAIL_CLIENT_ID": "test-client",
            "GOOGLE_GMAIL_CLIENT_SECRET": "test-secret",
            "GOOGLE_GMAIL_REDIRECT_URI": "http://127.0.0.1:8000/gmail/callback",
            "GMAIL_TOKEN_ENCRYPTION_KEY": Fernet.generate_key().decode(),
        })
        settings.start()
        self.addCleanup(settings.stop)

    async def test_oauth_state_is_bound_to_user(self):
        url, cookie = self.auth.authorization_url("alice")
        query = parse_qs(urlsplit(url).query)
        self.assertEqual(query["code_challenge_method"], ["S256"])
        with self.assertRaisesRegex(ValueError, "state"):
            await self.auth.exchange_code("code", query["state"][0], cookie, "bob", "session")
        with self.assertRaisesRegex(ValueError, "state"):
            await self.auth.exchange_code("code", "wrong", cookie, "alice", "session")

    def test_preview_uses_saved_owned_summary(self):
        summary = {"status": "Ready", "points": [
            {"text": "Payment is monthly.", "clause_refs": [{"page_number": 2}]}
        ]}
        with patch.object(self.service.rag_pipeline, "get_document_summary", return_value=summary) as get:
            preview = self.service.report_preview(uuid.UUID(int=1), "alice")
        get.assert_called_once_with(uuid.UUID(int=1), "alice")
        self.assertIn("Source pages: 2", preview["body"])
        self.assertEqual(len(preview["fingerprint"]), 64)

    def test_unready_summary_cannot_be_sent(self):
        with patch.object(self.service.rag_pipeline, "get_document_summary", return_value={"status": "Processing"}):
            with self.assertRaises(ValueError):
                self.service.report_preview(uuid.UUID(int=1), "alice")

    def test_token_storage_is_encrypted(self):
        encrypted = self.auth.seal({"refresh_token": "secret-token"})
        self.assertNotIn("secret-token", encrypted)
        self.assertEqual(self.auth.unseal(encrypted)["refresh_token"], "secret-token")
