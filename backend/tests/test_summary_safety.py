import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


class SummarySafetyTests(unittest.TestCase):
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

    def test_missing_substantive_reference_fails(self):
        response = SimpleNamespace(content='{"points":[{"text":"One","clause_refs":["a"]}]}')
        with patch.object(self.pipeline, "invoke_groq", return_value=response):
            with self.assertRaisesRegex(ValueError, "missing or invalid"):
                self.pipeline.reduce_document_summaries([
                    {"clause_ref": "a", "summary": "First"},
                    {"clause_ref": "b", "summary": "Second"},
                ])

    def test_summary_rejects_invented_receipt_and_survival_terms(self):
        source = "Client pays invoices in 30 days. Vendor liability is unlimited."
        for summary in ("Invoices are due within 30 days of receipt.",
                        "Vendor liability continues after termination.",
                        "Confidentiality applies during the contract and beyond."):
            with self.subTest(summary=summary), self.assertRaises(ValueError):
                self.pipeline._validate_summary_timing(summary, source)
        self.pipeline._validate_summary_timing("Invoices are due in 30 days.", source)
        self.pipeline._validate_summary_timing("Invoices are due within 30 days of receipt.",
                                               "Invoices are payable 30 days after they are received.")
        self.pipeline._validate_summary_timing("Confidentiality continues after termination.",
                                               "Confidentiality obligations survive termination.")

    def test_overview_retries_an_unsupported_timing_detail(self):
        import uuid
        bad = SimpleNamespace(content='{"points":[{"text":"Pay within 30 days of receipt.","clause_refs":["1"]}]}')
        good = SimpleNamespace(content='{"points":[{"text":"Pay invoices within 30 days.","clause_refs":["1"]}]}')
        rows = [(uuid.uuid4(), 1, "payment", "Pay invoices within 30 days.", 0)]
        with patch.object(self.pipeline, "invoke_groq", side_effect=[bad, good]) as invoke:
            result = self.pipeline._ai_overview(uuid.uuid4(), rows)
        self.assertEqual(invoke.call_count, 2)
        self.assertEqual(result[0]["text"], "Pay invoices within 30 days.")

    def test_shortening_preserves_all_references(self):
        points = [{"text": str(i), "clause_refs": [str(i)]} for i in range(12)]
        shortened = self.pipeline.concise_summary_points(points)
        self.assertEqual(len(shortened), 8)
        self.assertEqual({r for p in shortened for r in p["clause_refs"]}, {str(i) for i in range(12)})

    def test_invalid_json_is_not_silently_used(self):
        with patch.object(self.pipeline, "invoke_groq", return_value=SimpleNamespace(content="")):
            with self.assertRaises(ValueError):
                self.pipeline.reduce_document_summaries([{"clause_ref": "a", "summary": "First"}])

    def test_transient_failure_retries_with_limiter(self):
        error = RuntimeError("temporary")
        error.response = SimpleNamespace(status_code=503, headers={"retry-after": "90"})
        with patch.object(self.pipeline, "llm") as llm, \
             patch.object(self.pipeline, "groq_request_limiter") as limiter, \
             patch.object(self.pipeline.time, "sleep") as sleep:
            llm.invoke.side_effect = [error, "ok"]
            self.assertEqual(self.pipeline.invoke_groq("test"), "ok")
            self.assertEqual(limiter.wait_for_slot.call_count, 2)
            sleep.assert_called_once_with(30)

    def test_summary_cache_version_changes_key(self):
        from backend import cache_service
        current = cache_service.summary_cache_key("u", "d", "hash", model="m")
        with patch.object(cache_service, "SUMMARY_PROMPT_VERSION", 1):
            previous = cache_service.summary_cache_key("u", "d", "hash", model="m")
        self.assertNotEqual(current, previous)

    def test_skipped_clauses_are_not_reduced(self):
        import uuid
        from backend.cache_service import SUMMARY_PROMPT_VERSION

        document_id, first, second = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
        clauses = [
            SimpleNamespace(id=first, document_id=document_id, page_number=1, clause_type="heading", full_text="Title", clause_order=1),
            SimpleNamespace(id=second, document_id=document_id, page_number=1, clause_type="payment", full_text="Pay monthly", clause_order=2),
        ]
        prefix = f"v{SUMMARY_PROMPT_VERSION}:"
        saved = [
            SimpleNamespace(clause_id=first, summary_text=prefix + "SKIP"),
            SimpleNamespace(clause_id=second, summary_text=prefix + "Pay monthly."),
        ]
        db = MagicMock()
        db.scalars.side_effect = [SimpleNamespace(all=lambda: clauses), SimpleNamespace(all=lambda: clauses), SimpleNamespace(all=lambda: saved)]
        db.get.return_value = SimpleNamespace()
        session = MagicMock()
        session.__enter__.return_value = db
        with patch.object(self.pipeline, "SessionLocal", return_value=session), \
             patch.object(self.pipeline, "reduce_document_summaries", return_value=[
                 {"text": "Pay monthly.", "clause_refs": [str(second)]}
             ]) as reduce:
            self.pipeline.run_document_summary(document_id, "user")
        self.assertEqual([item["clause_ref"] for item in reduce.call_args.args[0]], [str(second)])

    def test_published_summary_uses_source_not_generated_claims(self):
        clause = SimpleNamespace(id="c", document_id="d", page_number=2,
                                 clause_type="payment", full_text="Pay invoices in 30 days.")
        points = [{"text": "Pay in 30 days of receipt and waive all disputes.",
                   "clause_refs": [{"clause_id": "c", "page_number": 99, "page_url": "/wrong"}]}]
        result = self.pipeline._ground_summary_points(points, [clause])
        self.assertEqual(result[0]["text"], clause.full_text)
        self.assertEqual(result[0]["clause_refs"][0]["page_url"], "/documents/d/pages/2")
        points[0]["clause_refs"][0]["clause_id"] = "another-document-clause"
        with self.assertRaises(ValueError):
            self.pipeline._ground_summary_points(points, [clause])
