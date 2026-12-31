"""Celery jobs and user-scoped task-status records for existing pipeline work."""

from __future__ import annotations

import logging
import json
import uuid
from datetime import datetime
from typing import Any, Callable

from celery.result import AsyncResult
from celery.signals import worker_ready
from sqlalchemy import DateTime, String, Text, func, select
from sqlalchemy.orm import Mapped, mapped_column

from . import rag_pipeline
from .celery_app import celery_app

logger = logging.getLogger(__name__)


class BackgroundJob(rag_pipeline.Base):
    """Minimal ownership record so task IDs cannot be queried across accounts."""

    __tablename__ = "background_jobs"

    task_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String, index=True, nullable=False)
    document_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    task_type: Mapped[str] = mapped_column(String(80), nullable=False)
    arguments_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    status: Mapped[str] = mapped_column(String(24), default="PENDING", nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )


class TaskQueueUnavailable(RuntimeError):
    pass


def enqueue_task(task, args: list[Any], *, user_id: str, document_id: str | None, task_type: str) -> str:
    """Persist task ownership before publishing and return its opaque task ID."""
    task_id = str(uuid.uuid4())
    with rag_pipeline.SessionLocal() as db:
        db.add(BackgroundJob(
            task_id=task_id,
            user_id=user_id,
            document_id=document_id,
            task_type=task_type,
            arguments_json=json.dumps(args),
            status="PENDING",
        ))
        db.commit()
    try:
        # Store sensitive identifiers/arguments in PostgreSQL; Redis receives only an opaque job ID.
        task.apply_async(args=[], task_id=task_id)
    except Exception as exc:
        with rag_pipeline.SessionLocal() as db:
            record = db.get(BackgroundJob, task_id)
            if record:
                record.status = "FAILURE"
                record.error_message = "The job could not be queued. Check Redis and the Celery worker."
                db.commit()
        logger.error("Celery publish failed (%s)", type(exc).__name__)
        raise TaskQueueUnavailable from exc
    return task_id


def get_user_job(task_id: str, user_id: str) -> BackgroundJob | None:
    with rag_pipeline.SessionLocal() as db:
        return db.scalar(select(BackgroundJob).where(
            BackgroundJob.task_id == task_id,
            BackgroundJob.user_id == user_id,
        ))


def task_status_response(task_id: str, user_id: str) -> dict[str, Any] | None:
    """Return safe task progress only when the authenticated owner matches."""
    record = get_user_job(task_id, user_id)
    if record is None:
        return None
    state = record.status
    info: dict[str, Any] = {}
    try:
        result = AsyncResult(task_id, app=celery_app)
        celery_state = result.state
        if celery_state != "PENDING" or state == "PENDING":
            state = celery_state
        if isinstance(result.info, dict):
            info = result.info
    except Exception as exc:
        logger.warning("Celery status lookup unavailable (%s)", type(exc).__name__)

    status_map = {
        "PENDING": "Queued",
        "RECEIVED": "Queued",
        "STARTED": "Processing",
        "PROGRESS": "Processing",
        "SUCCESS": "Success",
        "FAILURE": "Error",
        "REVOKED": "Error",
    }
    public_status = status_map.get(state, "Unknown")
    return {
        "task_id": task_id,
        "status": public_status,
        "progress": info.get("progress") if isinstance(info.get("progress"), (int, float)) else None,
        "message": info.get("stage") or ("Task completed." if public_status == "Success" else None),
        "error": record.error_message if public_status == "Error" else None,
    }


def _set_task_record(task_id: str, status: str, error_message: str | None = None) -> None:
    with rag_pipeline.SessionLocal() as db:
        record = db.get(BackgroundJob, task_id)
        if record:
            record.status = status
            record.error_message = error_message
            db.commit()


def _job_arguments(task, expected_types: set[str] | None = None) -> list[Any]:
    """Load task inputs from PostgreSQL so Redis contains no user/document arguments."""
    task_id = task.request.id
    with rag_pipeline.SessionLocal() as db:
        record = db.get(BackgroundJob, task_id)
        if record is None or (expected_types and record.task_type not in expected_types):
            raise RuntimeError("Task record is missing or has an unexpected type")
        arguments = json.loads(record.arguments_json or "[]")
    if not isinstance(arguments, list):
        raise RuntimeError("Task arguments are invalid")
    return arguments


def _progress(task, stage: str, percent: int) -> None:
    try:
        task.update_state(state="PROGRESS", meta={"stage": stage, "progress": max(0, min(100, percent))})
    except Exception as exc:
        # Losing progress reporting must not abort the underlying legal document job.
        logger.warning("Could not publish Celery progress (%s)", type(exc).__name__)


def mark_document_error(document_id: str, user_id: str, message: str) -> None:
    document_uuid = uuid.UUID(document_id)
    with rag_pipeline.SessionLocal() as db:
        document = db.scalar(select(rag_pipeline.Document).where(
            rag_pipeline.Document.id == document_uuid,
            rag_pipeline.Document.user_id == user_id,
        ))
        if document and not (document.status == "Error" and document.processing_error):
            # Ingestion may already have saved a more useful extraction/OCR error.
            document.status = "Error"
            document.processing_error = message[:2000]
            db.commit()


def _run_failure(
    task, task_type: str, exc: Exception, entity_error: Callable[[str], None] | None = None
) -> str:
    task_id = task.request.id
    safe_error = f"{task_type} failed ({type(exc).__name__}). Check the document or analysis status for details."
    if entity_error:
        try:
            entity_error(safe_error)
        except Exception as state_exc:
            logger.error("Failed to persist job error (%s)", type(state_exc).__name__)
    _set_task_record(task_id, "FAILURE", safe_error)
    logger.error("Celery task failed task_id=%s type=%s", task_id, task_type)
    return safe_error


def _ensure_embedder() -> None:
    rag_pipeline.initialize_embedding_model()


@worker_ready.connect
def warm_embedding_model(**kwargs) -> None:
    """Load the model before the first upload reaches the worker."""
    try:
        _ensure_embedder()
    except Exception as exc:
        logger.warning("Model warmup failed (%s); will retry on demand", type(exc).__name__)


@celery_app.task(bind=True, name="backend.tasks.process_document")
def process_document_task(self) -> dict[str, Any]:
    task_id = self.request.id
    try:
        document_id, user_id = _job_arguments(self, {"pdf_ingestion", "pdf_ingestion_retry"})
        status = rag_pipeline.get_document_status(uuid.UUID(document_id), user_id)
        if status["status"] == "Ready":
            _set_task_record(task_id, "SUCCESS")
            return {"status": "Success"}
        _progress(self, "Loading the embedding model", 3)
        _ensure_embedder()
        def report(stage: str, percent: int) -> None:
            _progress(self, stage, percent)
        rag_pipeline.ingest_document(uuid.UUID(document_id), progress_callback=report)
        status = rag_pipeline.get_document_status(uuid.UUID(document_id), user_id)
        if status["status"] != "Ready":
            raise RuntimeError("PDF extraction or indexing failed")
        _progress(self, "Document ready", 100)
        _set_task_record(task_id, "SUCCESS")
        return {"status": "Success"}
    except Exception as exc:
        try:
            document_id, user_id = _job_arguments(self, {"pdf_ingestion", "pdf_ingestion_retry"})
            error_handler = lambda msg: mark_document_error(document_id, user_id, msg)
        except Exception:
            error_handler = None
        safe_error = _run_failure(self, "PDF processing", exc, error_handler)
        raise RuntimeError(safe_error) from None


@celery_app.task(bind=True, name="backend.tasks.rebuild_document_index")
def rebuild_document_index_task(self) -> dict[str, Any]:
    task_id = self.request.id
    try:
        document_id, user_id = _job_arguments(self, {"index_rebuild"})
        status = rag_pipeline.get_document_status(uuid.UUID(document_id), user_id)
        if status["status"] == "Ready":
            _set_task_record(task_id, "SUCCESS")
            return {"status": "Success"}
        _progress(self, "Rebuilding the Chroma search index", 10)
        _ensure_embedder()
        rag_pipeline.rebuild_document_index(uuid.UUID(document_id), user_id)
        status = rag_pipeline.get_document_status(uuid.UUID(document_id), user_id)
        if status["status"] != "Ready":
            raise RuntimeError("Search index rebuild failed")
        _progress(self, "Search index ready", 100)
        _set_task_record(task_id, "SUCCESS")
        return {"status": "Success"}
    except Exception as exc:
        try:
            document_id, user_id = _job_arguments(self, {"index_rebuild"})
            error_handler = lambda msg: mark_document_error(document_id, user_id, msg)
        except Exception:
            error_handler = None
        safe_error = _run_failure(self, "Index rebuild", exc, error_handler)
        raise RuntimeError(safe_error) from None


def mark_summary_error(document_id: str, user_id: str, message: str) -> None:
    with rag_pipeline.SessionLocal() as db:
        summary = db.get(rag_pipeline.DocumentSummary, uuid.UUID(document_id))
        if summary and summary.user_id == user_id and summary.status == "Processing":
            summary.status = "Error"
            summary.error_message = message[:2000]
            db.commit()


@celery_app.task(bind=True, name="backend.tasks.summarize_document")
def summarize_document_task(self) -> dict[str, Any]:
    task_id = self.request.id
    try:
        document_id, user_id = _job_arguments(self, {"document_summary"})
        state = rag_pipeline.get_document_summary(uuid.UUID(document_id), user_id)
        if state["status"] == "Ready":
            _set_task_record(task_id, "SUCCESS")
            return {"status": "Success"}
        _progress(self, "Summarizing clauses", 5)
        def report(stage: str, percent: int) -> None:
            _progress(self, stage, percent)
        rag_pipeline.run_document_summary(uuid.UUID(document_id), user_id, progress_callback=report)
        state = rag_pipeline.get_document_summary(uuid.UUID(document_id), user_id)
        if state["status"] != "Ready":
            raise RuntimeError("Summary generation failed")
        _progress(self, "Summary ready", 100)
        _set_task_record(task_id, "SUCCESS")
        return {"status": "Success"}
    except Exception as exc:
        try:
            document_id, user_id = _job_arguments(self, {"document_summary"})
            error_handler = lambda msg: mark_summary_error(document_id, user_id, msg)
        except Exception:
            error_handler = None
        safe_error = _run_failure(self, "Summarization", exc, error_handler)
        raise RuntimeError(safe_error) from None


def mark_issue_error(document_id: str, user_id: str, perspective: str, message: str) -> None:
    with rag_pipeline.SessionLocal() as db:
        analysis = db.scalar(select(rag_pipeline.IssueAnalysis).where(
            rag_pipeline.IssueAnalysis.document_id == uuid.UUID(document_id),
            rag_pipeline.IssueAnalysis.user_id == user_id,
            rag_pipeline.IssueAnalysis.perspective == perspective,
        ))
        if analysis and analysis.status == "Processing":
            analysis.status = "Error"
            analysis.error_message = message[:2000]
            db.commit()


@celery_app.task(bind=True, name="backend.tasks.review_document_issues")
def review_document_issues_task(self) -> dict[str, Any]:
    task_id = self.request.id
    try:
        document_id, user_id, perspective = _job_arguments(self, {"risk_review"})
        state = rag_pipeline.get_issue_analysis(uuid.UUID(document_id), user_id, perspective)
        if state["status"] == "Ready":
            _set_task_record(task_id, "SUCCESS")
            return {"status": "Success"}
        _progress(self, "Reviewing clauses for the selected role", 5)
        rag_pipeline.run_issue_analysis(uuid.UUID(document_id), user_id, perspective)
        state = rag_pipeline.get_issue_analysis(uuid.UUID(document_id), user_id, perspective)
        if state["status"] != "Ready":
            raise RuntimeError("Issue analysis failed")
        _progress(self, "Risk review ready", 100)
        _set_task_record(task_id, "SUCCESS")
        return {"status": "Success"}
    except Exception as exc:
        if rag_pipeline.is_temporary_review_error(exc) and self.request.retries < 2:
            raise self.retry(countdown=15 * (self.request.retries + 1), max_retries=2)
        try:
            document_id, user_id, perspective = _job_arguments(self, {"risk_review"})
            error_handler = lambda msg: mark_issue_error(document_id, user_id, perspective, msg)
        except Exception:
            error_handler = None
        safe_error = _run_failure(self, "Risk review", exc, error_handler)
        raise RuntimeError(safe_error) from None


def mark_comparison_error(comparison_id: str, user_id: str, message: str) -> None:
    with rag_pipeline.SessionLocal() as db:
        comparison = db.scalar(select(rag_pipeline.DocumentComparison).where(
            rag_pipeline.DocumentComparison.id == uuid.UUID(comparison_id),
            rag_pipeline.DocumentComparison.user_id == user_id,
        ))
        if comparison and comparison.status == "Processing":
            comparison.status = "Error"
            comparison.error_message = message[:2000]
            db.commit()


@celery_app.task(bind=True, name="backend.tasks.compare_documents")
def compare_documents_task(self) -> dict[str, Any]:
    task_id = self.request.id
    try:
        comparison_id, user_id = _job_arguments(self, {"document_comparison"})
        state = rag_pipeline.get_document_comparison(uuid.UUID(comparison_id), user_id)
        if state["status"] == "Ready":
            _set_task_record(task_id, "SUCCESS")
            return {"status": "Success"}
        _progress(self, "Comparing matched clauses", 5)
        rag_pipeline.run_document_comparison(uuid.UUID(comparison_id), user_id)
        state = rag_pipeline.get_document_comparison(uuid.UUID(comparison_id), user_id)
        if state["status"] != "Ready":
            raise RuntimeError("Document comparison failed")
        _progress(self, "Comparison ready", 100)
        _set_task_record(task_id, "SUCCESS")
        return {"status": "Success"}
    except Exception as exc:
        try:
            comparison_id, user_id = _job_arguments(self, {"document_comparison"})
            error_handler = lambda msg: mark_comparison_error(comparison_id, user_id, msg)
        except Exception:
            error_handler = None
        safe_error = _run_failure(self, "Document comparison", exc, error_handler)
        raise RuntimeError(safe_error) from None
