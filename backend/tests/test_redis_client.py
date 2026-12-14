import unittest
from unittest.mock import patch

from backend import redis_client


class FakeClient:
    def __init__(self, result=True):
        self.result = result
        self.closed = False

    async def ping(self):
        return self.result

    async def aclose(self):
        self.closed = True


class RedisClientTests(unittest.IsolatedAsyncioTestCase):
    async def test_ping_and_close(self):
        fake = FakeClient()
        with patch.object(redis_client, "_client", fake):
            self.assertTrue(await redis_client.ping_redis())
            await redis_client.close_redis_client()
            self.assertTrue(fake.closed)
            self.assertIsNone(redis_client._client)

    async def test_connection_failure_is_reported_as_false(self):
        async def broken_client():
            raise ConnectionError("offline")

        with patch.object(redis_client, "get_redis_client", broken_client):
            self.assertFalse(await redis_client.ping_redis())
