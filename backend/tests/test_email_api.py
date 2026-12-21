import os
import json
import unittest
import uuid
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi import HTTPException
from fastapi.testclient import TestClient


class EmailApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost/test")
        os.environ.setdefault("GROQ_API_KEY", "test-key")
        with patch("chromadb.PersistentClient", return_value=MagicMock()):
            from backend import main
        cls.main = main

    def setUp(self):
        self.main.app.dependency_overrides[self.main.current_user_id] = lambda: "alice"
        self.addCleanup(self.main.app.dependency_overrides.clear)
        self.client = TestClient(self.main.app)
        self.addCleanup(self.client.close)
        self.payload = {
            "request_id": str(uuid.uuid4()), "recipient": "client@example.com",
            "subject": "Contract", "body": "Approved message", "confirmed": True,
        }
        patches = [
            patch.object(self.main, "require_gmail_origin"),
            patch.object(self.main.gmail_auth, "connected", return_value=True),
            patch.object(self.main.gmail_service, "create_email_delivery", return_value=True),
            patch.object(self.main.gmail_service, "run_delivery", new_callable=AsyncMock),
        ]
        self.patches = patches
        self.mocks = [item.start() for item in patches]
        for item in patches:
            self.addCleanup(item.stop)

    def test_approved_request_is_queued_for_current_user(self):
        response = self.client.post("/api/email/send", json=self.payload)
        self.assertEqual(response.status_code, 202)
        self.assertEqual(response.json()["status"], "Pending")
        self.mocks[2].assert_called_once_with(
            uuid.UUID(self.payload["request_id"]), "alice",
            {"to": ["client@example.com"], "subject": "Contract", "body": "Approved message"},
        )
        self.mocks[3].assert_awaited_once_with(uuid.UUID(self.payload["request_id"]), "alice")

    def test_invalid_or_unconfirmed_requests_never_queue(self):
        for changes in ({"recipient": "bad"}, {"subject": " "}, {"body": " "},
                        {"confirmed": False}, {"confirmed": "true"}):
            with self.subTest(changes=changes):
                response = self.client.post("/api/email/send", json={**self.payload, **changes})
                self.assertEqual(response.status_code, 422)
                self.assertFalse(response.json()["success"])
        missing = dict(self.payload)
        del missing["body"]
        self.assertEqual(self.client.post("/api/email/send", json=missing).status_code, 422)
        self.mocks[2].assert_not_called()
        self.mocks[3].assert_not_awaited()

    def test_unauthorized_and_disconnected_requests_do_not_queue(self):
        def unauthorized():
            raise HTTPException(401, "Login required")
        self.main.app.dependency_overrides[self.main.current_user_id] = unauthorized
        response = self.client.post("/api/email/send", json=self.payload)
        self.assertEqual(response.status_code, 401)
        self.assertFalse(response.json()["success"])
        self.main.app.dependency_overrides[self.main.current_user_id] = lambda: "alice"
        self.mocks[1].return_value = False
        self.assertEqual(self.client.post("/api/email/send", json=self.payload).status_code, 409)
        self.mocks[3].assert_not_awaited()

    def test_duplicate_is_not_queued_again(self):
        self.mocks[2].return_value = False
        with patch.object(self.main.gmail_service, "delivery_status",
                          return_value={"status": "Sent", "delivery_id": self.payload["request_id"]}):
            response = self.client.post("/api/email/send", json=self.payload)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "Sent")
        self.mocks[3].assert_not_awaited()

    def test_conflicting_request_id_is_rejected(self):
        self.mocks[2].side_effect = ValueError("Request ID is unavailable or belongs to a different email.")
        response = self.client.post("/api/email/send", json=self.payload)
        self.assertEqual(response.status_code, 409)
        self.assertFalse(response.json()["success"])
        self.mocks[3].assert_not_awaited()

    def test_idempotency_checks_owner_and_exact_content(self):
        self.patches[2].stop()
        service = self.main.gmail_service
        db = MagicMock()
        db.get.return_value = None
        request_id = uuid.uuid4()
        arguments = {"to": ["client@example.com"], "subject": "Contract", "body": "Approved message"}
        with patch.object(service.rag_pipeline, "SessionLocal") as session, \
                patch.object(service.gmail_auth, "seal", side_effect=json.dumps), \
                patch.object(service.gmail_auth, "unseal", side_effect=json.loads):
            session.return_value.__enter__.return_value = db
            self.assertTrue(service.create_email_delivery(request_id, "alice", arguments))
            saved = db.add.call_args.args[0]
            db.get.return_value = saved
            self.assertFalse(service.create_email_delivery(request_id, "alice", arguments))
            with self.assertRaises(ValueError):
                service.create_email_delivery(request_id, "bob", arguments)
            with self.assertRaises(ValueError):
                service.create_email_delivery(request_id, "alice", {**arguments, "body": "Changed"})
