import time
import os
import uuid
import unittest
from unittest.mock import MagicMock, patch

from backend import cache_service


class FakeRedis:
    def __init__(self):
        self.values = {}
        self.expirations = {}

    async def get(self, key):
        expiry = self.expirations.get(key)
        if expiry is not None and expiry <= time.monotonic():
            self.values.pop(key, None)
            self.expirations.pop(key, None)
            return None
        return self.values.get(key)

    async def set(self, key, value, ex):
        self.values[key] = value
        self.expirations[key] = time.monotonic() + ex
        return True

    async def scan_iter(self, match, count=200):
        import fnmatch
        for key in list(self.values):
            if fnmatch.fnmatch(key, match):
                yield key

    async def unlink(self, *keys):
        removed = 0
        for key in keys:
            removed += int(self.values.pop(key, None) is not None)
            self.expirations.pop(key, None)
        return removed


class CacheServiceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.client = FakeRedis()

        async def get_client():
            return self.client

        self.get_client_patch = patch.object(cache_service.redis_client, "get_redis_client", get_client)
        self.get_client_patch.start()
        self.addCleanup(self.get_client_patch.stop)

    async def test_cache_miss_then_hit_and_ttl(self):
        key = cache_service.rag_cache_key(
            "user-a", "doc-a", "Can I terminate?", model="llm", top_k=6,
            embedding_model="embed",
        )
        self.assertIsNone(await cache_service.get_json(key))
        payload = {"answer": "See page 2", "citations": []}
        self.assertTrue(await cache_service.set_json(key, payload, 30))
        self.assertEqual(await cache_service.get_json(key), payload)
        self.assertGreater(self.client.expirations[key] - time.monotonic(), 0)

    async def test_cache_entry_expires(self):
        key = cache_service.summary_cache_key("u", "d", "fp", model="llm")
        await cache_service.set_json(key, {"status": "Ready"}, 1)
        self.client.expirations[key] = time.monotonic() - 1
        self.assertIsNone(await cache_service.get_json(key))

    async def test_starting_summary_preserves_chat_and_answers(self):
        os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost/test")
        os.environ.setdefault("GROQ_API_KEY", "test-key")
        with patch("chromadb.PersistentClient", return_value=MagicMock()):
            from backend import main
        document_id = uuid.uuid4()
        chat_key = cache_service.chat_key("owner", str(document_id))
        answer_key = cache_service.rag_cache_key("owner", str(document_id), "question", model="m", top_k=6, embedding_model="e")
        summary_key = cache_service.summary_cache_key("owner", str(document_id), "fp", model="m")
        for key in (chat_key, answer_key, summary_key):
            await cache_service.set_json(key, {"saved": True}, 60)
        with patch.object(main.rag_pipeline, "start_document_summary", return_value=({"status": "Processing"}, True)), \
             patch.object(main.celery_tasks, "enqueue_task", return_value="job"):
            await main.start_summary(document_id, "owner")
        self.assertIsNone(await cache_service.get_json(summary_key))
        self.assertEqual(await cache_service.get_json(chat_key), {"saved": True})
        self.assertEqual(await cache_service.get_json(answer_key), {"saved": True})

    async def test_invalidation_only_removes_requested_user_document(self):
        key_a = cache_service.rag_cache_key(
            "user-a", "doc-a", "question", model="llm", top_k=4, embedding_model="e"
        )
        key_other_doc = cache_service.rag_cache_key(
            "user-a", "doc-b", "question", model="llm", top_k=4, embedding_model="e"
        )
        key_other_user = cache_service.rag_cache_key(
            "user-b", "doc-a", "question", model="llm", top_k=4, embedding_model="e"
        )
        for key in (key_a, key_other_doc, key_other_user):
            await cache_service.set_json(key, {"answer": key}, 60)

        self.assertEqual(await cache_service.invalidate_document_cache("user-a", "doc-a"), 1)
        self.assertIsNone(await cache_service.get_json(key_a))
        self.assertIsNotNone(await cache_service.get_json(key_other_doc))
        self.assertIsNotNone(await cache_service.get_json(key_other_user))

    def test_keys_are_scoped_and_do_not_expose_sensitive_inputs(self):
        key_a = cache_service.rag_cache_key(
            "secret-user", "private-document", "sensitive question", model="llm",
            top_k=6, embedding_model="e",
        )
        key_b = cache_service.rag_cache_key(
            "another-user", "private-document", "sensitive question", model="llm",
            top_k=6, embedding_model="e",
        )
        self.assertNotEqual(key_a, key_b)
        for sensitive_value in ("secret-user", "private-document", "sensitive question"):
            self.assertNotIn(sensitive_value, key_a)


class CacheFailureTests(unittest.IsolatedAsyncioTestCase):
    async def test_redis_errors_degrade_to_cache_miss(self):
        async def broken_client():
            raise ConnectionError("redis offline")

        with patch.object(cache_service.redis_client, "get_redis_client", broken_client):
            self.assertIsNone(await cache_service.get_json("irrelevant"))
            self.assertFalse(await cache_service.set_json("irrelevant", {"x": 1}, 10))
            self.assertEqual(await cache_service.invalidate_document_cache("u", "d"), 0)
