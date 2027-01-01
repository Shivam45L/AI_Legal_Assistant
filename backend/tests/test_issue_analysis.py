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
        monthly = "Client pays interest of 2% per month."
        result = self.analyze(2, "monthly", monthly, monthly)
        self.assertEqual(len(result["flags"]), 1)
        self.assertEqual(result["flags"][0]["evidence"], monthly)
        annual = "Client pays interest of 20% per annum."
        self.assertEqual(len(self.analyze(20, "annual", annual, annual)["flags"]), 1)
        self.assertFalse(self.analyze(18, "annual", "18% annually", "Client pays interest of 18% annually.")["flags"])

    def test_unknown_and_old_period_never_assume_annual(self):
        text = "Interest is 30%."
        for period in (None, "unknown", "unclear"):
            result = self.analyze(30, period, text, text)
            self.assertEqual(result["flags"][0]["title"], "Interest terms require review")
            self.assertEqual(result["record"]["values"]["interest_period"], "unknown")

    def test_missing_or_wrong_model_values_do_not_hide_source_interest(self):
        text = "Client pays invoices in 30 days. Late payments incur interest of 2% per month."
        for rate, period, quote in ((None, None, None), (2, "annual", "invented"), (1, "monthly", "")):
            with self.subTest(rate=rate, period=period):
                result = self.analyze(rate, period, quote, text, bearer="vendor")
                self.assertEqual(result["flags"][0]["title"], "High interest rate")
                self.assertEqual(result["flags"][0]["evidence"], text)
                self.assertEqual(result["record"]["values"]["interest_rate_percent"], 2)
                self.assertEqual(result["record"]["values"]["interest_period"], "monthly")

    def test_ambiguous_interest_requires_review(self):
        for text in ("Client pays interest of 30%.", "Interest is 2% per month.",
                     "Client pays interest of 2% per month or 24% per year.",
                     "Client pays interest at the lesser of 2% per month and the legal maximum."):
            with self.subTest(text=text):
                result = self.analyze(2, "monthly", None, text)
                self.assertEqual(result["flags"][0]["title"], "Interest terms require review")

    def test_unrelated_percentages_and_nonfinancial_interest(self):
        for text in ("Client has an ownership interest of 30%.", "Avoid conflicts of interest.",
                     "Client pays interest of 1% per month. VAT is 25%."):
            with self.subTest(text=text):
                self.assertFalse(self.analyze(30, "annual", text, text)["flags"])

    def test_old_saved_reviews_are_invalidated(self):
        analysis = SimpleNamespace(status="Ready", extracted_values_json='{"records": []}')
        db = MagicMock()
        db.scalar.side_effect = [SimpleNamespace(status="Ready"), analysis]
        session = MagicMock()
        session.__enter__.return_value = db
        with patch.object(self.pipeline, "SessionLocal", return_value=session):
            self.assertEqual(self.pipeline.get_issue_analysis("d", "u", "client")["status"], "NotStarted")
        self.assertEqual(self.pipeline._issue_checkpoint(analysis)["records"], [])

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
