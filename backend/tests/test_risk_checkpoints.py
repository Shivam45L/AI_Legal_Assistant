import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


class RiskCheckpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost/test")
        os.environ.setdefault("GROQ_API_KEY", "test-key")
        chroma = patch("chromadb.PersistentClient", return_value=MagicMock())
        chroma.start()
        cls.addClassCleanup(chroma.stop)
        from backend import rag_pipeline
        cls.pipeline = rag_pipeline

    def test_batch_reviews_each_id_once(self):
        clauses = [SimpleNamespace(id=str(i), document_id="d", page_number=1, clause_order=i,
                                   clause_type="other", full_text="Clause text") for i in range(2)]
        content = json.dumps({"clauses": [
            {"id": str(i), "values": {}, "flags": []} for i in range(2)
        ]})
        with patch.object(self.pipeline, "invoke_groq", return_value=SimpleNamespace(content=content)) as groq:
            results = self.pipeline._analyze_issue_batch(clauses, "client")
        self.assertEqual(groq.call_count, 1)
        self.assertEqual(len(results), 2)

    def test_resume_uses_saved_records(self):
        clauses = [SimpleNamespace(id=str(i), full_text="Text") for i in range(2)]
        analysis = SimpleNamespace(status="Processing", extracted_values_json=None, error_message=None)
        db = MagicMock()
        db.scalars.return_value.all.return_value = clauses
        session = MagicMock()
        session.__enter__.return_value = db

        def review(batch, perspective):
            if batch[0].id == "1":
                raise self.pipeline.GroqTemporaryError("temporary")
            return [{"record": {"clause_id": "0"}, "flags": []}]

        with patch.object(self.pipeline, "SessionLocal", return_value=session), \
             patch.object(self.pipeline, "_locked_issue_analysis", return_value=analysis), \
             patch.object(self.pipeline, "_analysis_batches", return_value=[[clauses[0]], [clauses[1]]]), \
             patch.object(self.pipeline, "_analyze_issue_batch", side_effect=review):
            with self.assertRaises(self.pipeline.GroqTemporaryError):
                self.pipeline.run_issue_analysis("d", "u", "client")
        saved = json.loads(analysis.extracted_values_json)
        self.assertEqual([r["record"]["clause_id"] for r in saved["records"]], ["0"])
        self.assertEqual(analysis.status, "Processing")

        with patch.object(self.pipeline, "SessionLocal", return_value=session), \
             patch.object(self.pipeline, "_locked_issue_analysis", return_value=analysis), \
             patch.object(self.pipeline, "_analysis_batches", return_value=[[clauses[0]], [clauses[1]]]), \
             patch.object(self.pipeline, "_analyze_issue_batch", return_value=[
                 {"record": {"clause_id": "1"}, "flags": []}
             ]) as groq, patch.object(self.pipeline, "_missing_clause_flags", return_value=[]):
            self.pipeline.run_issue_analysis("d", "u", "client")
        self.assertEqual(groq.call_count, 1)
        self.assertEqual(groq.call_args.args[0][0].id, "1")
        self.assertEqual(analysis.status, "Ready")

    def test_metrics_count_api_retries(self):
        error = RuntimeError("limited")
        error.status_code = 429
        metrics = {"api_calls": 0, "retries": 0, "failures": 0}
        token = self.pipeline.groq_metrics.set(metrics)
        try:
            with patch.object(self.pipeline, "wait_for_groq_slot") as shared, \
                 patch.object(self.pipeline, "groq_request_limiter"), \
                 patch.object(self.pipeline.time, "sleep"), patch.object(self.pipeline, "llm") as llm:
                llm.invoke.side_effect = [error, "ok"]
                self.assertEqual(self.pipeline.invoke_groq("test"), "ok")
                self.assertEqual(shared.call_count, 2)
        finally:
            self.pipeline.groq_metrics.reset(token)
        self.assertEqual(metrics, {"api_calls": 2, "retries": 1, "failures": 1})

    def test_shared_limit_rejects_wait_beyond_deadline(self):
        from backend import shared_groq_limit
        client = MagicMock()
        client.eval.return_value = 61000
        with patch.object(shared_groq_limit, "_client", return_value=client):
            with self.assertRaises(TimeoutError):
                shared_groq_limit.wait_for_groq_slot(4, max_wait=1)
