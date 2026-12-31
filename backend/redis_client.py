"""Lazy asynchronous Redis connection shared by API cache operations."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv
from redis.asyncio import Redis

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env", override=False)

# Compose exposes Redis on IPv4; localhost can try an unreachable IPv6 address first.
REDIS_URL = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0").strip()
REDIS_CONNECT_TIMEOUT_SECONDS = float(os.getenv("REDIS_CONNECT_TIMEOUT_SECONDS", "1.5"))
REDIS_SOCKET_TIMEOUT_SECONDS = float(os.getenv("REDIS_SOCKET_TIMEOUT_SECONDS", "1.5"))

_client: Redis | None = None


async def get_redis_client() -> Redis:
    """Return a lazy async client; creating it does not require Redis to be up."""
    global _client
    if _client is None:
        _client = Redis.from_url(
            REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=REDIS_CONNECT_TIMEOUT_SECONDS,
            socket_timeout=REDIS_SOCKET_TIMEOUT_SECONDS,
            health_check_interval=30,
        )
    return _client


async def ping_redis() -> bool:
    """Check Redis without making Redis availability a startup requirement."""
    try:
        client = await get_redis_client()
        return bool(await client.ping())
    except Exception:
        return False


async def close_redis_client() -> None:
    """Close the async connection pool during application shutdown."""
    global _client
    client, _client = _client, None
    if client is not None:
        try:
            await client.aclose()
        except Exception:
            # Shutdown should continue even if Redis has already disappeared.
            pass


def set_redis_client_for_testing(client: Redis | None) -> None:
    """Replace the lazy client in unit tests; not used by application routes."""
    global _client
    _client = client
