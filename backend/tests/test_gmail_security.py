import logging
import os
import unittest
import uuid
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import parse_qs, urlsplit

from cryptography.fernet import Fernet


class GmailSecurityTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost/test")
        os.environ.setdefault("GROQ_API_KEY", "test-key")
        with patch("chromadb.PersistentClient", return_value=MagicMock()):
            from backend import gmail_auth, gmail_security, gmail_service
        cls.auth, cls.security, cls.service = gmail_auth, gmail_security, gmail_service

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

    def test_oauth_state_is_hashed_and_bound_to_session(self):
        db = MagicMock()
        with patch.object(self.auth.rag_pipeline, "SessionLocal") as session:
            session.return_value.__enter__.return_value = db
            url, _ = self.auth.start_authorization("alice", "session-one")
            state = parse_qs(urlsplit(url).query)["state"][0]
            row = db.add.call_args.args[0]
            self.assertEqual(row.state_hash, self.auth.hash_value(state))
            self.assertEqual(row.session_hash, self.auth.hash_value("session-one"))
            db.execute.return_value.scalar_one_or_none.return_value = None
            with self.assertRaisesRegex(ValueError, "state"):
                self.auth.consume_authorization(state, "alice", "different-session")
            params = db.execute.call_args.args[0].compile().params
            self.assertIn(self.auth.hash_value("different-session"), params.values())
            self.assertIn("alice", params.values())
            db.execute.return_value.scalar_one_or_none.return_value = row.state_hash
            self.auth.consume_authorization(state, "alice", "session-one")
            db.execute.return_value.scalar_one_or_none.return_value = None
            with self.assertRaisesRegex(ValueError, "state"):
                self.auth.consume_authorization(state, "alice", "session-one")

    async def test_swapped_google_token_cannot_be_used(self):
        db = MagicMock()
        db.get.return_value.encrypted_token = self.auth.seal({
            "identifier": "alice", "scope": self.auth.SCOPE, "refresh_token": "secret",
        })
        with patch.object(self.auth.rag_pipeline, "SessionLocal") as session, \
                patch.object(self.auth.httpx, "AsyncClient") as client:
            session.return_value.__enter__.return_value = db
            self.assertFalse(self.auth.connected("bob"))
            with self.assertRaises(ValueError):
                await self.auth.access_token("bob")
            client.assert_not_called()

    async def test_swapped_delivery_is_never_sent(self):
        request_id = uuid.uuid4()
        row = SimpleNamespace(
            id=request_id, identifier="bob", document_id=None, status="Pending",
            encrypted_payload=self.service.seal_delivery({
                "arguments": {"to": ["client@example.com"], "subject": "S", "body": "B"},
                "request_fingerprint": "unused",
            }, "alice", request_id),
        )
        db = MagicMock()
        db.scalar.return_value = row
        with patch.object(self.service.rag_pipeline, "SessionLocal") as session, \
                patch.object(self.service.gmail_agent, "send_approved_email", new_callable=AsyncMock) as send:
            session.return_value.__enter__.return_value = db
            await self.service.run_delivery(request_id, "bob")
        self.assertEqual(row.status, "Failed")
        send.assert_not_awaited()

    async def test_unexpected_send_error_is_uncertain(self):
        request_id = uuid.uuid4()
        args = {"to": ["client@example.com"], "subject": "S", "body": "B"}
        row = SimpleNamespace(
            id=request_id, identifier="alice", document_id=None, status="Pending",
            encrypted_payload=self.service.seal_delivery({
                "arguments": args, "request_fingerprint": self.service.email_fingerprint(args),
            }, "alice", request_id),
        )
        db = MagicMock()
        db.scalar.return_value = row
        db.get.return_value = row
        with patch.object(self.service.rag_pipeline, "SessionLocal") as session, \
                patch.object(self.service.gmail_agent, "send_approved_email", new_callable=AsyncMock,
                             side_effect=TimeoutError()) as send:
            session.return_value.__enter__.return_value = db
            await self.service.run_delivery(request_id, "alice")
            await self.service.run_delivery(request_id, "alice")
        self.assertEqual(row.status, "Unknown")
        send.assert_awaited_once()

    def test_access_log_removes_oauth_query(self):
        record = logging.LogRecord("uvicorn.access", logging.INFO, "", 0, "%s",
                                   ("client", "GET", "/gmail/callback?code=secret&state=secret"), None)
        self.auth.AccessLogRedactor().filter(record)
        self.assertEqual(record.args[2], "/gmail/callback")

    def test_private_logging_filter(self):
        record = logging.LogRecord("httpx", logging.DEBUG, "", 0, "sensitive", (), None)
        token = self.security._private_request.set(True)
        try:
            self.assertFalse(self.security.PrivateGmailLogFilter().filter(record))
        finally:
            self.security._private_request.reset(token)
