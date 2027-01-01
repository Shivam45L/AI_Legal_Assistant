"""Privacy-scoped Redis caches for answer and summary response payloads."""

from __future__ import annotations

import hashlib
import json
import logging
import os
import uuid
from typing import Any

from . import redis_client

logger = logging.getLogger(__name__)
CACHE_NAMESPACE = "jurisai:cache:v1"
SUMMARY_PROMPT_VERSION = 7
def _ttl_from_env(name: str, default: int) -> int:
    try:
        return max(1, int(os.getenv(name, str(default))))
    except (TypeError, ValueError):
        logger.warning("Invalid %s value; using the default TTL", name)
        return default


RAG_CACHE_TTL_SECONDS = _ttl_from_env("RAG_CACHE_TTL_SECONDS", 3600)
SUMMARY_CACHE_TTL_SECONDS = _ttl_from_env("SUMMARY_CACHE_TTL_SECONDS", 86400)
CHAT_TTL_SECONDS = _ttl_from_env("CHAT_TTL_SECONDS", 3600)
CHAT_LIMIT = 5


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _json_digest(value: dict[str, Any]) -> str:
    normalized = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return _digest(normalized)


def chat_key(user_id: str, document_id: str) -> str:
    return f"{CACHE_NAMESPACE}:chat:{_digest(user_id)}:{_digest(str(document_id))}:recent"


async def read_chat(key: str) -> dict | None:
    try:
        client = await redis_client.get_redis_client()
        raw = await client.get(key)
        return json.loads(raw) if raw else {"turns": []}
    except Exception as exc:
        logger.warning("Chat memory unavailable (%s)", type(exc).__name__)
        return None


async def reset_chat(key: str) -> bool:
    # A new version prevents an older in-flight answer from reviving a cleared chat.
    return await set_json(key, {"version": uuid.uuid4().hex, "turns": []}, CHAT_TTL_SECONDS)


async def append_turn(key: str, chat: dict, question: str, result: dict) -> bool:
    turn = {"question": question, "answer": result["answer"], "citations": result.get("citations", [])}
    updated = {"version": uuid.uuid4().hex, "turns": [*chat["turns"], turn][-CHAT_LIMIT:]}
    try:
        client = await redis_client.get_redis_client()
        async with client.pipeline() as pipe:
            await pipe.watch(key)
            raw = await pipe.get(key)
            current = json.loads(raw) if raw else {}
            if current.get("version") != chat.get("version"):
                return False
            pipe.multi()
            pipe.set(key, json.dumps(updated), ex=CHAT_TTL_SECONDS)
            await pipe.execute()
        return True
    except Exception as exc:
        logger.warning("Chat memory write failed (%s)", type(exc).__name__)
        return False


def rag_cache_key(
    user_id: str,
    document_id: str,
    question: str,
    *,
    model: str,
    top_k: int,
    embedding_model: str,
    source_fingerprint: str = "",
    history: list | None = None,
) -> str:
    """Build a key that scopes by user, document, question, and answer settings.

    The key contains only SHA-256 digests, never a username, question, or clause text.
    """
    scope_user = _digest(user_id)
    scope_document = _digest(str(document_id))
    scope_query = _json_digest({
        "question": " ".join(question.split()),
        "model": model,
        "top_k": int(top_k),
        "embedding_model": embedding_model,
        "source_fingerprint": source_fingerprint,
        "prompt_version": 3,
        "history": history or [],
    })
    return f"{CACHE_NAMESPACE}:rag:{scope_user}:{scope_document}:{scope_query}"


def summary_cache_key(
    user_id: str,
    document_id: str,
    source_fingerprint: str,
    *,
    model: str,
) -> str:
    """Build a document-version-specific summary key without exposing its inputs."""
    scope_user = _digest(user_id)
    scope_document = _digest(str(document_id))
    scope_version = _json_digest({
        "source_fingerprint": source_fingerprint,
        "model": model,
        "prompt_version": SUMMARY_PROMPT_VERSION,
    })
    return f"{CACHE_NAMESPACE}:summary:{scope_user}:{scope_document}:{scope_version}"


async def get_json(key: str) -> dict[str, Any] | None:
    """Read cached JSON. Redis and malformed-value failures degrade to a cache miss."""
    try:
        client = await redis_client.get_redis_client()
        raw = await client.get(key)
        if raw is None:
            return None
        value = json.loads(raw)
        return value if isinstance(value, dict) else None
    except Exception as exc:
        logger.warning("Redis cache read unavailable (%s)", type(exc).__name__)
        return None


async def set_json(key: str, value: dict[str, Any], ttl_seconds: int) -> bool:
    """Write cached JSON with a positive TTL; return False on Redis failure."""
    try:
        client = await redis_client.get_redis_client()
        await client.set(key, json.dumps(value, ensure_ascii=False), ex=max(1, int(ttl_seconds)))
        return True
    except Exception as exc:
        logger.warning("Redis cache write unavailable (%s)", type(exc).__name__)
        return False


async def invalidate_document_cache(
    user_id: str, document_id: str, *, kinds: tuple[str, ...] = ("rag", "summary", "chat")
) -> int:
    """Clear the requested cache kinds for this user's document."""
    try:
        client = await redis_client.get_redis_client()
        user_scope = _digest(user_id)
        document_scope = _digest(str(document_id))
        deleted = 0
        for kind in kinds:
            pattern = f"{CACHE_NAMESPACE}:{kind}:{user_scope}:{document_scope}:*"
            batch: list[str] = []
            async for key in client.scan_iter(match=pattern, count=200):
                batch.append(key)
                if len(batch) >= 200:
                    deleted += int(await client.unlink(*batch))
                    batch.clear()
            if batch:
                deleted += int(await client.unlink(*batch))
        return deleted
    except Exception as exc:
        logger.warning("Redis cache invalidation unavailable (%s)", type(exc).__name__)
        return 0
