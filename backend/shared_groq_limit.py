"""Coordinate Groq request starts across API and worker processes."""

import time
import uuid
from functools import lru_cache

from redis import Redis

from .redis_client import REDIS_URL, REDIS_CONNECT_TIMEOUT_SECONDS, REDIS_SOCKET_TIMEOUT_SECONDS


@lru_cache(maxsize=1)
def _client():
    return Redis.from_url(
        REDIS_URL, socket_connect_timeout=REDIS_CONNECT_TIMEOUT_SECONDS,
        socket_timeout=REDIS_SOCKET_TIMEOUT_SECONDS,
    )


_RESERVE = """
local now = redis.call('TIME')
local ms = now[1] * 1000 + math.floor(now[2] / 1000)
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', ms - 60000)
if redis.call('ZCARD', KEYS[1]) < tonumber(ARGV[1]) then
    redis.call('ZADD', KEYS[1], ms, ARGV[2])
    redis.call('PEXPIRE', KEYS[1], 60000)
    return 0
end
local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
return math.max(1, tonumber(oldest[2]) + 60000 - ms)
"""


def wait_for_groq_slot(limit: int, max_wait: float = 60) -> None:
    """Fail closed if Redis is unavailable rather than bypass the shared limit."""
    deadline = time.monotonic() + max_wait
    while True:
        delay_ms = _client().eval(_RESERVE, 1, "jurisai:groq:requests:v1", limit, uuid.uuid4().hex)
        if not delay_ms:
            return
        delay = delay_ms / 1000
        if time.monotonic() + delay > deadline:
            raise TimeoutError("Shared Groq rate limit is busy. Please retry later.")
        time.sleep(delay)
