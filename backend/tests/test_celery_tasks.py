"""Task-contract tests use mocks; they do not contact Groq, PostgreSQL, or Chroma."""

import importlib.util
import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


CELERY_AVAILABLE = importlib.util.find_spec("celery") is not None


class FakeChromaCollection:
    def add(self, **kwargs): pass
    def delete(self, **kwargs): pass


class FakeChromaClient:
    def get_or_create_collection(self, name):
        return FakeChromaCollection()


@unittest.skipUnless(CELERY_AVAILABLE, "Install requirements.txt to run Celery task tests")
class CeleryTaskTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost/test")
        os.environ.setdefault("GROQ_API_KEY", "test-key")
        cls._chroma_patch = patch("chromadb.PersistentClient", return_value=FakeChromaClient())
        cls._chroma_patch.start()
        from backend import tasks
        cls.tasks = tasks
        cls.addClassCleanup(cls._chroma_patch.stop)

    def test_pdf_task_reuses_existing_ingestion_and_publishes_progress(self):
        task = self.tasks.process_document_task
        before = {"status": "Processing", "document_id": "d"}
        after = {"status": "Ready", "document_id": "d"}
        with patch.object(self.tasks, "_ensure_embedder") as embedder, \
             patch.object(self.tasks, "_job_arguments", return_value=[
                 "00000000-0000-0000-0000-000000000001", "user"
             ]), \
             patch.object(self.tasks, "_progress"), \
             patch.object(self.tasks.rag_pipeline, "get_document_status", side_effect=[before, after]), \
             patch.object(self.tasks.rag_pipeline, "ingest_document") as ingest, \
             patch.object(self.tasks, "_set_task_record"):
            result = task.apply(args=[], task_id="test-task", throw=True).get()
        self.assertEqual(result, {"status": "Success"})
        embedder.assert_called_once()
        ingest.assert_called_once()
        self.assertTrue(callable(ingest.call_args.kwargs["progress_callback"]))

    def test_failed_pdf_task_marks_failure_and_reraises_for_celery(self):
        task = self.tasks.process_document_task
        with patch.object(self.tasks, "_ensure_embedder"), \
             patch.object(self.tasks, "_job_arguments", return_value=[
                 "00000000-0000-0000-0000-000000000001", "user"
             ]), \
             patch.object(self.tasks, "_progress"), \
             patch.object(self.tasks.rag_pipeline, "get_document_status", return_value={"status": "Processing"}), \
             patch.object(self.tasks.rag_pipeline, "ingest_document", side_effect=RuntimeError("sensitive OCR text")), \
             patch.object(self.tasks, "mark_document_error") as mark_error, \
             patch.object(self.tasks, "_set_task_record") as set_record:
            with self.assertRaises(RuntimeError):
                task.apply(args=[], task_id="test-failure", throw=True).get()
        mark_error.assert_called_once()
        set_record.assert_called_with("test-failure", "FAILURE", unittest.mock.ANY)
        self.assertNotIn("sensitive OCR text", str(set_record.call_args.args[2]))

    def test_task_status_is_hidden_from_non_owner(self):
        with patch.object(self.tasks, "get_user_job", return_value=None) as lookup:
            response = self.tasks.task_status_response("opaque-task", "user-b")
        self.assertIsNone(response)
        lookup.assert_called_once_with("opaque-task", "user-b")

    def test_task_status_returns_safe_progress_for_owner(self):
        record = SimpleNamespace(status="PENDING", error_message=None)
        result = SimpleNamespace(state="PROGRESS", info={"stage": "OCR page 2", "progress": 40})
        with patch.object(self.tasks, "get_user_job", return_value=record), \
             patch.object(self.tasks, "AsyncResult", return_value=result):
            response = self.tasks.task_status_response("opaque-task", "user-a")
        self.assertEqual(response["status"], "Processing")
        self.assertEqual(response["progress"], 40)


@unittest.skipUnless(CELERY_AVAILABLE, "Install requirements.txt to run pipeline integration mock tests")
class IngestionPipelineMockTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost/test")
        os.environ.setdefault("GROQ_API_KEY", "test-key")
        cls._chroma_patch = patch("chromadb.PersistentClient", return_value=FakeChromaClient())
        cls._chroma_patch.start()
        from backend import rag_pipeline
        cls.pipeline = rag_pipeline
        cls.addClassCleanup(cls._chroma_patch.stop)

    def test_ocr_embedding_and_chroma_stages_are_called(self):
        pipeline = self.pipeline
        document_id = pipeline.uuid.uuid4()
        document = pipeline.Document(
            id=document_id, user_id="user", filename="mock.pdf", content_type="application/pdf",
            pdf_bytes=b"mock-pdf", status="Processing",
        )

        class FakeSession:
            def __enter__(self): return self
            def __exit__(self, *args): return False
            def get(self, model, key): return document
            def execute(self, *args): return None
            def flush(self): pass
            def add(self, item): pass
            def commit(self): pass
            def rollback(self): pass

        class FakeReader:
            is_encrypted = False
            pages = [object(), object()]

            def __init__(self, source): pass

        scanned, digital = MagicMock(), MagicMock()
        scanned.get_textpage.return_value.get_text_bounded.return_value = "1. Payment terms apply."
        digital.get_textpage.return_value.get_text_bounded.return_value = (
            "2. The customer must pay all invoices within thirty days of receipt."
        )

        class FakePdfium:
            def __enter__(self): return [scanned, digital]
            def __exit__(self, *args): return False

        class FakeEmbedder:
            def encode(self, texts, normalize_embeddings=True):
                return type("Vectors", (), {"tolist": lambda self: [[0.1, 0.2] for _ in texts]})()

        progress = []
        with patch.object(pipeline, "SessionLocal", FakeSession), \
             patch.object(pipeline, "delete_document_vectors"), \
             patch.object(pipeline, "PdfReader", FakeReader), \
             patch.object(pipeline.pdfium, "PdfDocument", return_value=FakePdfium()), \
             patch.object(pipeline, "ocr_pdf_page", return_value="OCR payment text") as ocr, \
             patch.object(pipeline, "embedder", FakeEmbedder()), \
             patch.object(pipeline.chunks_collection, "add") as chroma_add:
            pipeline.ingest_document(document_id, progress_callback=lambda stage, percent: progress.append(stage))
        ocr.assert_called_once_with(scanned)
        chroma_add.assert_called_once()
        indexed = " ".join(chroma_add.call_args.kwargs["documents"])
        self.assertIn("OCR payment text", indexed)
        self.assertIn("thirty days", indexed)
        self.assertEqual(document.status, "Ready")
        self.assertIn("Generating embeddings", progress)
