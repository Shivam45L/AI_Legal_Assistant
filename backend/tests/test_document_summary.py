import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


class DocumentSummaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost/test")
        os.environ.setdefault("GROQ_API_KEY", "test-key")
        chroma = patch("chromadb.PersistentClient", return_value=MagicMock())
        chroma.start()
        cls.addClassCleanup(chroma.stop)
        from backend import rag_pipeline
        cls.pipeline = rag_pipeline

    def summaries(self, count):
        return [
            {"clause_ref": str(i), "summary": "Clause summary " + "x" * 85}
            for i in range(count)
        ]

    def reduce_response(self, prompt):
        batch = json.loads(prompt.split("\n", 1)[1])
        refs = list(dict.fromkeys(ref for point in batch for ref in point["clause_refs"]))
        return SimpleNamespace(content=json.dumps({
            "points": [{"text": "Combined", "clause_refs": refs}]
        }))

    def test_small_document_uses_one_reduction(self):
        with patch.object(self.pipeline, "invoke_groq", side_effect=self.reduce_response) as groq:
            result = self.pipeline.reduce_document_summaries(self.summaries(2))
        self.assertEqual(groq.call_count, 1)
        self.assertEqual(result[0]["clause_refs"], ["0", "1"])

    def test_large_document_reduces_multiple_levels(self):
        with patch.object(self.pipeline, "SUMMARY_BATCH_CHARS", 350), \
             patch.object(self.pipeline, "invoke_groq", side_effect=self.reduce_response) as groq:
            result = self.pipeline.reduce_document_summaries(self.summaries(12))
        self.assertGreater(groq.call_count, 1)
        self.assertEqual(set(result[0]["clause_refs"]), {str(i) for i in range(12)})
        for call in groq.call_args_list:
            self.assertLessEqual(len(call.args[0].split("\n", 1)[1]), 350)

    def test_invalid_reference_is_rejected_at_each_stage(self):
        response = SimpleNamespace(content='{"points":[{"text":"Wrong","clause_refs":["unknown"]}]}')
        with patch.object(self.pipeline, "invoke_groq", return_value=response):
            with self.assertRaisesRegex(ValueError, "invalid clause references"):
                self.pipeline.reduce_document_summaries(self.summaries(1))
        with patch.object(self.pipeline, "SUMMARY_BATCH_CHARS", 200), \
             patch.object(self.pipeline, "invoke_groq", return_value=SimpleNamespace(
                 content='{"points":[{"text":"Wrong","clause_refs":["1"]}]}'
             )):
            with self.assertRaisesRegex(ValueError, "invalid clause references"):
                self.pipeline.reduce_document_summaries(self.summaries(2))

    def test_empty_or_invalid_responses_fail(self):
        for content in ["", "not JSON", "{}", '{"points":[]}', '{"points":[null]}']:
            with self.subTest(content=content), patch.object(
                self.pipeline, "invoke_groq", return_value=SimpleNamespace(content=content)
            ):
                with self.assertRaises(ValueError):
                    self.pipeline.reduce_document_summaries(self.summaries(1))

    def test_reduction_stops_at_level_limit(self):
        def unchanged(prompt):
            batch = json.loads(prompt.split("\n", 1)[1])
            return SimpleNamespace(content=json.dumps({"points": batch}))

        with patch.object(self.pipeline, "SUMMARY_BATCH_CHARS", 200), \
             patch.object(self.pipeline, "SUMMARY_MAX_REDUCTION_LEVELS", 2), \
             patch.object(self.pipeline, "invoke_groq", side_effect=unchanged):
            with self.assertRaisesRegex(ValueError, "maximum number of levels"):
                self.pipeline.reduce_document_summaries(self.summaries(3))
