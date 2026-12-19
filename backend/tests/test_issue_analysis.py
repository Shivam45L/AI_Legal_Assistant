import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


class IssueAnalysisTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost/test")
        os.environ.setdefault("GROQ_API_KEY", "test-key")
        chroma = patch("chromadb.PersistentClient", return_value=MagicMock())
        chroma.start()
        cls.addClassCleanup(chroma.stop)
        from backend import rag_pipeline
        cls.pipeline = rag_pipeline

    def analyze(self, rate, period, quote, text, bearer="client", perspective="client"):
        clause = SimpleNamespace(id="c1", document_id="d1", page_number=2,
                                 clause_order=1, clause_type="payment", full_text=text)
        response = SimpleNamespace(content=json.dumps({
            "values": {"interest_rate_percent": rate, "interest_period": period,
                       "risk_bearer": bearer, "value_quotes": {"interest_rate_percent": quote}},
            "flags": [],
        }))
        with patch.object(self.pipeline, "invoke_groq", return_value=response):
            return self.pipeline._analyze_clause_issues(clause, perspective)

    def test_monthly_and_annual_thresholds(self):
        monthly = "Interest is 2% per month."
        result = self.analyze(2, "monthly", monthly, monthly)
        self.assertEqual(len(result["flags"]), 1)
        self.assertEqual(result["flags"][0]["evidence"], monthly)
        annual = "Interest is 20% per annum."
        self.assertEqual(len(self.analyze(20, "annual", annual, annual)["flags"]), 1)
        self.assertFalse(self.analyze(18, "annual", "18% annually", "18% annually")["flags"])

    def test_unknown_and_old_period_never_assume_annual(self):
        text = "Interest is 30%."
        for period in (None, "unknown", "unclear"):
            result = self.analyze(30, period, text, text)
            self.assertFalse(result["flags"])
            self.assertEqual(result["record"]["values"]["interest_period"], "unknown")

    def test_ambiguous_or_unsupported_evidence_is_rejected(self):
        cases = [
            ("monthly", "2% per month", "Interest is 2%."),
            ("annual", "2% per month", "Interest is 2% per month."),
            ("monthly", "2% per month or 24% per year", "2% per month or 24% per year"),
            ("monthly", "2% on monthly invoices", "2% on monthly invoices"),
        ]
        for period, quote, text in cases:
            with self.subTest(quote=quote):
                self.assertFalse(self.analyze(2, period, quote, text)["flags"])

    def test_perspective_filter_remains_in_effect(self):
        text = "Client pays interest of 2% per month."
        self.assertFalse(self.analyze(2, "monthly", text, text, perspective="vendor")["flags"])

    def test_missing_checklist_keywords_describe_detection_only(self):
        clauses = [SimpleNamespace(full_text="Payment due monthly. Confidential information is protected.")]
        flags = self.pipeline._missing_clause_flags(clauses, "d1")
        self.assertEqual({flag["category"] for flag in flags}, {"dispute_resolution", "data_protection"})
        for flag in flags:
            self.assertIn("not detected in the extracted text", flag["description"])
            self.assertIn("Review threshold", flag["description"])
