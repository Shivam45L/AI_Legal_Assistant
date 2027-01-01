import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


class ReliabilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost/test")
        os.environ.setdefault("GROQ_API_KEY", "test-key")
        chroma = patch("chromadb.PersistentClient", return_value=MagicMock())
        chroma.start()
        cls.addClassCleanup(chroma.stop)
        from backend import rag_pipeline
        cls.pipeline = rag_pipeline
        shared_limit = patch.object(rag_pipeline, "wait_for_groq_slot")
        shared_limit.start()
        cls.addClassCleanup(shared_limit.stop)

    def test_chunk_settings_require_positive_smaller_overlap(self):
        self.pipeline.validate_chunk_settings(10, 2)
        for words, overlap in [(0, 1), (10, 0), (10, 10), (10, 11), (-1, -2)]:
            with self.subTest(words=words, overlap=overlap), self.assertRaises(ValueError):
                self.pipeline.validate_chunk_settings(words, overlap)

    def test_docker_uses_chroma_server_without_opening_local_storage(self):
        with patch.dict(os.environ, {"CHROMA_HOST": "chroma", "CHROMA_PORT": "8000"}), \
             patch.object(self.pipeline.chromadb, "HttpClient") as remote, \
             patch.object(self.pipeline.chromadb, "PersistentClient") as local:
            self.assertIs(self.pipeline.create_chroma_client(), remote.return_value)
            remote.assert_called_once_with(host="chroma", port=8000)
            local.assert_not_called()

    def test_local_setup_keeps_persistent_chroma_storage(self):
        with patch.dict(os.environ, {"CHROMA_HOST": ""}), \
             patch.object(self.pipeline.chromadb, "HttpClient") as remote, \
             patch.object(self.pipeline.chromadb, "PersistentClient") as local:
            self.assertIs(self.pipeline.create_chroma_client(), local.return_value)
            local.assert_called_once_with(path=self.pipeline.CHROMA_PATH)
            remote.assert_not_called()

    def test_pdf_validation(self):
        pipeline = self.pipeline
        for encrypted, pages in [(True, [1]), (False, [])]:
            with patch.object(pipeline, "PdfReader", return_value=SimpleNamespace(
                is_encrypted=encrypted, pages=pages
            )), self.assertRaises(ValueError):
                pipeline.read_validated_pdf(b"pdf")
        with patch.object(pipeline, "PdfReader", side_effect=Exception("bad file")):
            with self.assertRaisesRegex(ValueError, "could not be read"):
                pipeline.read_validated_pdf(b"invalid")
        reader = SimpleNamespace(is_encrypted=False, pages=[1])
        with patch.object(pipeline, "PdfReader", return_value=reader):
            self.assertIs(pipeline.read_validated_pdf(b"pdf"), reader)

    def test_rate_limit_retries_with_capped_delay(self):
        pipeline = self.pipeline
        error = RuntimeError("limited")
        error.response = SimpleNamespace(status_code=429, headers={"retry-after": "90"})
        with patch.object(pipeline, "llm") as llm, \
             patch.object(pipeline, "groq_request_limiter") as limiter, \
             patch.object(pipeline.time, "sleep") as sleep:
            llm.invoke.side_effect = [error, error, "answer"]
            self.assertEqual(pipeline.invoke_groq("question"), "answer")
            self.assertEqual(llm.invoke.call_count, 3)
            self.assertEqual(limiter.wait_for_slot.call_count, 3)
            self.assertEqual([call.args[0] for call in sleep.call_args_list], [30, 30])

    def test_rate_limit_exhaustion_and_other_errors(self):
        pipeline = self.pipeline
        error = RuntimeError("limited")
        error.status_code = 429
        with patch.object(pipeline, "llm") as llm, \
             patch.object(pipeline, "groq_request_limiter"), patch.object(pipeline.time, "sleep"):
            llm.invoke.side_effect = error
            with self.assertRaises(pipeline.GroqRateLimitError):
                pipeline.invoke_groq("question")
            self.assertEqual(llm.invoke.call_count, 3)
            llm.invoke.side_effect = ValueError("other")
            with self.assertRaises(ValueError):
                pipeline.invoke_groq("question")

    def test_bad_json_is_different_from_not_found(self):
        pipeline = self.pipeline
        session = MagicMock()
        session.__enter__.return_value.scalar.return_value = SimpleNamespace(status="Ready")
        embedder = MagicMock()
        collection = MagicMock()
        collection.query.return_value = {
            "ids": [["c"]], "documents": [["text"]], "metadatas": [[{"page_number": 1}]]
        }
        with patch.object(pipeline, "SessionLocal", return_value=session), \
             patch.object(pipeline, "embedder", embedder), \
             patch.object(pipeline, "chunks_collection", collection), \
             patch.object(pipeline, "invoke_groq") as groq:
            groq.return_value = SimpleNamespace(content="invalid JSON")
            with self.assertRaisesRegex(RuntimeError, "could not be read"):
                pipeline.answer_question("document", "user", "question")
            groq.return_value = SimpleNamespace(content='{"answer":"not found","claims":[]}')
            self.assertEqual(pipeline.answer_question("document", "user", "question"),
                             {"answer": "not found", "claims": [], "citations": []})
