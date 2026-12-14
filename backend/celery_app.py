"""Celery application using the configured Redis broker and result backend."""

from __future__ import annotations

import os
from pathlib import Path

from celery import Celery
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(PROJECT_ROOT / ".env", override=False)

REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0").strip()
CELERY_BROKER_URL = os.getenv("CELERY_BROKER_URL", "").strip() or REDIS_URL
CELERY_RESULT_BACKEND = os.getenv("CELERY_RESULT_BACKEND", "").strip() or REDIS_URL
CELERY_RESULT_TTL_SECONDS = max(60, int(os.getenv("CELERY_RESULT_TTL_SECONDS", "86400")))
_REDIS_CONNECT_TIMEOUT = float(os.getenv("REDIS_CONNECT_TIMEOUT_SECONDS", "1.5"))
_REDIS_SOCKET_TIMEOUT = float(os.getenv("REDIS_SOCKET_TIMEOUT_SECONDS", "1.5"))

celery_app = Celery(
    "jurisai",
    broker=CELERY_BROKER_URL,
    backend=CELERY_RESULT_BACKEND,
    include=["backend.tasks"],
)
celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    task_track_started=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    broker_connection_timeout=_REDIS_CONNECT_TIMEOUT,
    task_publish_retry=False,
    result_expires=CELERY_RESULT_TTL_SECONDS,
    broker_transport_options={
        "visibility_timeout": CELERY_RESULT_TTL_SECONDS,
        "socket_connect_timeout": _REDIS_CONNECT_TIMEOUT,
        "socket_timeout": _REDIS_SOCKET_TIMEOUT,
    },
    result_backend_transport_options={
        "visibility_timeout": CELERY_RESULT_TTL_SECONDS,
        "socket_connect_timeout": _REDIS_CONNECT_TIMEOUT,
        "socket_timeout": _REDIS_SOCKET_TIMEOUT,
        "retry_policy": {"timeout": _REDIS_SOCKET_TIMEOUT},
    },
    timezone="UTC",
    enable_utc=True,
)
