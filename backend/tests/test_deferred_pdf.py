"""Exercise deferred PDF reads with real SQL and isolated in-memory storage."""
import os
import unittest
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from sqlalchemy import create_engine, event, delete
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient
from PyPDF2 import PdfReader, PdfWriter


class DeferredPdfTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost/test")
        os.environ.setdefault("GROQ_API_KEY", "test-key")
        with patch("chromadb.PersistentClient", return_value=MagicMock()):
            from backend import rag_pipeline
        cls.rag = rag_pipeline

    def setUp(self):
        self.engine = create_engine(
            "sqlite://", poolclass=StaticPool, connect_args={"check_same_thread": False}
        )
        self.addCleanup(self.engine.dispose)
        for table in (self.rag.Document.__table__, self.rag.Clause.__table__):
            table.create(self.engine)
        self.sessions = sessionmaker(self.engine, expire_on_commit=False)
        patcher = patch.object(self.rag, "SessionLocal", self.sessions)
        patcher.start()
        self.addCleanup(patcher.stop)
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        output = BytesIO()
        writer.write(output)
        self.pdf = output.getvalue()
        self.doc = self.rag.save_uploaded_pdf("sample.pdf", "owner", self.pdf)
        self.sql = []
        event.listen(self.engine, "before_cursor_execute",
                     lambda conn, cursor, statement, parameters, context, many: self.sql.append(statement))

    def test_status_lookup_does_not_select_pdf_bytes(self):
        status = self.rag.get_document_status(self.doc, "owner")
        self.assertEqual(status["filename"], "sample.pdf")
        selects = [sql for sql in self.sql if sql.lstrip().upper().startswith("SELECT")]
        self.assertTrue(selects)
        for statement in selects:
            self.assertNotIn("pdf_bytes", statement.lower())

    def test_original_pdf_loads_inside_session_and_checks_owner(self):
        filename, content = self.rag.get_original_pdf(self.doc, "owner")
        self.assertEqual((filename, content), ("sample.pdf", self.pdf))
        self.assertTrue(any("pdf_bytes" in sql for sql in self.sql))
        with self.assertRaises(self.rag.DocumentNotFound):
            self.rag.get_original_pdf(self.doc, "another-user")

    def test_upload_and_citation_endpoints(self):
        from backend import main

        with patch.dict(main.app.dependency_overrides, {main.current_user_id: lambda: "owner"}):
            client = TestClient(main.app)
            self.addCleanup(client.close)
            with patch.object(main.celery_tasks, "enqueue_task", return_value="test-task") as enqueue:
                response = client.post(
                    "/documents?allow_duplicate=true",
                    files={"file": ("uploaded.pdf", self.pdf, "application/pdf")},
                )
            self.assertEqual(response.status_code, 202, response.text)
            enqueue.assert_called_once()
            document_id = response.json()["document_id"]
            response = client.get(f"/documents/{document_id}/pages/1")
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.headers["content-type"], "application/pdf")
            self.assertEqual(len(PdfReader(BytesIO(response.content)).pages), 1)
            self.assertEqual(client.get(f"/documents/{document_id}/pages/2").status_code, 404)

    def test_ingestion_question_and_both_rebuild_paths(self):
        rag = self.rag
        collection = MagicMock()
        embedder = MagicMock()
        embedder.encode.return_value = MagicMock()
        embedder.encode.return_value.tolist.return_value = [[0.1, 0.2]]
        with patch.object(rag, "chunks_collection", collection), \
             patch.object(rag, "embedder", embedder), \
             patch.object(rag, "ocr_pdf_page", return_value="1. Payment is due within thirty days."):
            # Real PDF parsing and real sessions exercise the deferred bytes.
            rag.ingest_document(self.doc)
            self.assertEqual(rag.get_document_status(self.doc, "owner")["status"], "Ready")
            collection.add.assert_called_once()
            collection.query.return_value = {
                "ids": [["chunk"]], "documents": [["Payment is due within thirty days."]],
                "metadatas": [[{"page_number": 1}]],
            }
            self.sql.clear()
            with patch.object(rag, "invoke_groq", return_value=SimpleNamespace(
                content='{"answer":"Thirty days","claims":[{"text":"Thirty days","citation_ids":["chunk"]}]}'
            )):
                answer = rag.answer_question(self.doc, "owner", "When is payment due?")
            self.assertEqual(answer["citations"][0]["page_number"], 1)
            self.assertFalse(any("pdf_bytes" in sql for sql in self.sql))
            rag.prepare_document_index_rebuild(self.doc, "owner")
            self.sql.clear()
            rag.rebuild_document_index(self.doc, "owner")
            self.assertEqual(rag.get_document_status(self.doc, "owner")["status"], "Ready")
            self.assertFalse(any("pdf_bytes" in sql for sql in self.sql))
            with self.sessions() as db:
                db.execute(delete(rag.Clause).where(rag.Clause.document_id == self.doc))
                db.commit()
            rag.prepare_document_index_rebuild(self.doc, "owner")
            self.sql.clear()
            rag.rebuild_document_index(self.doc, "owner")
            self.assertEqual(rag.get_document_status(self.doc, "owner")["status"], "Ready")
            self.assertTrue(any("pdf_bytes" in sql for sql in self.sql))
            self.assertEqual(rag.get_original_pdf(self.doc, "owner")[1], self.pdf)
