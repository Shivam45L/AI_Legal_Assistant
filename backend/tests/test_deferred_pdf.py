"""Exercise deferred PDF reads with real SQL and isolated in-memory storage."""
import os
import unittest
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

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

    def api_client(self):
        from backend import main

        override = patch.dict(main.app.dependency_overrides, {main.current_user_id: lambda: "owner"})
        override.start()
        self.addCleanup(override.stop)
        client = TestClient(main.app)
        self.addCleanup(client.close)
        return main, client

    def test_invalid_uploads_are_rejected_before_saving_or_queueing(self):
        main, client = self.api_client()
        empty = BytesIO()
        PdfWriter().write(empty)
        encrypted = PdfWriter()
        encrypted.add_blank_page(width=200, height=200)
        encrypted.encrypt("password")
        locked = BytesIO()
        encrypted.write(locked)
        with patch.object(main.celery_tasks, "enqueue_task") as enqueue, \
             patch.object(self.rag, "save_uploaded_pdf") as save:
            for content, message in [(b"not a PDF", "could not be read"),
                                     (empty.getvalue(), "at least one page"),
                                     (locked.getvalue(), "Encrypted")]:
                with self.subTest(message=message):
                    response = client.post("/documents", files={"file": ("bad.pdf", content, "application/pdf")})
                    self.assertEqual(response.status_code, 400)
                    self.assertIn(message, response.json()["detail"])
            save.assert_not_called()
            enqueue.assert_not_called()

    def test_blank_questions_are_rejected(self):
        main, client = self.api_client()
        with patch.object(self.rag, "answer_question") as answer:
            for question in ("", " \n\t "):
                response = client.post("/questions", json={"document_id": str(self.doc), "question": question})
                self.assertEqual(response.status_code, 422)
            answer.assert_not_called()

    def test_duplicate_upload_is_reused_and_queue_failure_marks_error(self):
        main, client = self.api_client()
        with patch.object(main.celery_tasks, "enqueue_task") as enqueue:
            response = client.post("/documents", files={"file": ("same.pdf", self.pdf, "application/pdf")})
            self.assertEqual(response.status_code, 409)
            self.assertEqual(response.json()["existing_document"]["document_id"], str(self.doc))
            enqueue.assert_not_called()
            enqueue.side_effect = main.celery_tasks.TaskQueueUnavailable
            response = client.post("/documents?allow_duplicate=true",
                                   files={"file": ("new-version.pdf", self.pdf, "application/pdf")})
            self.assertEqual(response.status_code, 503)
        with self.sessions() as db:
            from sqlalchemy import select
            failed = db.scalar(select(self.rag.Document).where(self.rag.Document.filename == "new-version.pdf"))
            self.assertEqual(failed.status, "Error")
            self.assertIn("could not be queued", failed.processing_error)

    def test_empty_extraction_fails_and_worker_preserves_reason(self):
        from backend import tasks

        tasks.BackgroundJob.__table__.create(self.engine)
        with patch.object(tasks.process_document_task, "apply_async"):
            task_id = tasks.enqueue_task(tasks.process_document_task, [str(self.doc), "owner"],
                                         user_id="owner", document_id=str(self.doc), task_type="pdf_ingestion")
        with patch.object(tasks, "_ensure_embedder"), patch.object(tasks, "_progress"), \
             patch.object(self.rag, "chunks_collection") as collection, \
             patch.object(self.rag, "ocr_pdf_page", return_value=""):
            with self.assertRaises(RuntimeError):
                tasks.process_document_task.apply(args=[], task_id=task_id, throw=True).get()
            collection.add.assert_not_called()
        state = self.rag.get_document_status(self.doc, "owner")
        self.assertEqual(state["status"], "Error")
        self.assertIn("No readable text", state["processing_error"])
        self.assertEqual(tasks.get_user_job(task_id, "owner").status, "FAILURE")

    def test_upload_worker_question_citation_flow_and_access_control(self):
        import json
        import numpy as np
        from PyPDF2.generic import DictionaryObject, NameObject, DecodedStreamObject

        main, client = self.api_client()
        tasks = main.celery_tasks
        tasks.BackgroundJob.__table__.create(self.engine)
        writer = PdfWriter()
        for text in ("Payment is due within thirty days after receipt of an invoice.",
                     "Termination requires sixty days of written notice to the other party."):
            writer.add_blank_page(width=400, height=400)
            page = writer.pages[-1]
            font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                     NameObject("/Subtype"): NameObject("/Type1"),
                                     NameObject("/BaseFont"): NameObject("/Helvetica")})
            page[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})})
            stream = DecodedStreamObject()
            stream.set_data(f"BT /F1 12 Tf 20 200 Td ({text}) Tj ET".encode())
            page[NameObject("/Contents")] = writer._add_object(stream)
        output = BytesIO()
        writer.write(output)
        with patch.object(tasks.process_document_task, "apply_async") as publish:
            response = client.post("/documents", files={"file": ("contract.pdf", output.getvalue(), "application/pdf")})
        self.assertEqual(response.status_code, 202, response.text)
        doc_id, task_id = response.json()["document_id"], response.json()["task_id"]
        publish.assert_called_once_with(args=[], task_id=task_id)
        self.assertEqual(client.get(f"/documents/{doc_id}").json()["status"], "Processing")
        with patch.object(main.cache_service, "read_chat", new_callable=AsyncMock, return_value={"turns": []}), \
             patch.object(main.cache_service, "get_json", new_callable=AsyncMock, return_value=None), \
             patch.object(main.cache_service, "set_json", new_callable=AsyncMock), \
             patch.object(main.cache_service, "append_turn", new_callable=AsyncMock, return_value=True), \
             patch.object(tasks, "_ensure_embedder"), patch.object(tasks, "_progress"), \
             patch.object(self.rag, "embedder") as embedder, \
             patch.object(self.rag, "chunks_collection") as collection, \
             patch.object(self.rag, "ocr_pdf_page") as ocr:
            payload = {"document_id": doc_id, "question": "How much termination notice is required?"}
            self.assertEqual(client.post("/questions", json=payload).status_code, 409)
            embedder.encode.side_effect = lambda texts, **kwargs: np.array([[0.1, 0.2] for _ in texts])
            try:
                tasks.process_document_task.apply(args=[], task_id=task_id, throw=True).get()
            except RuntimeError:
                self.fail(client.get(f"/documents/{doc_id}").json())
            ocr.assert_not_called()
            self.assertEqual(client.get(f"/documents/{doc_id}").json()["status"], "Ready")
            self.assertEqual(tasks.get_user_job(task_id, "owner").status, "SUCCESS")
            indexed = collection.add.call_args.kwargs
            second = next(i for i, metadata in enumerate(indexed["metadatas"]) if metadata["page_number"] == 2)
            chunk_id = indexed["ids"][second]
            collection.query.return_value = {"ids": [[chunk_id]], "documents": [[indexed["documents"][second]]],
                                              "metadatas": [[indexed["metadatas"][second]]]}
            with patch.object(self.rag, "invoke_groq", return_value=SimpleNamespace(content=json.dumps({
                "answer": "Sixty days.", "claims": [{"text": "Sixty days.", "citation_ids": [chunk_id]}]
            }))):
                response = client.post("/questions", json=payload)
            self.assertEqual(response.status_code, 200, response.text)
            citation = response.json()["citations"][0]
            self.assertEqual(citation["page_number"], 2)
            page = client.get(citation["page_url"])
            self.assertEqual(page.status_code, 200)
            pdf = PdfReader(BytesIO(page.content))
            self.assertEqual(len(pdf.pages), 1)
            self.assertIn("sixty days", pdf.pages[0].extract_text())
            self.assertEqual(client.get(f"/documents/{doc_id}/pages/3").status_code, 404)
            with patch.dict(main.app.dependency_overrides, {main.current_user_id: lambda: "another-user"}):
                self.assertEqual(client.get(f"/documents/{doc_id}").status_code, 404)
                self.assertEqual(client.post("/questions", json=payload).status_code, 404)
                self.assertEqual(client.get(citation["page_url"]).status_code, 404)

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
