import os
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


class DocumentMatchingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://test:test@localhost/test")
        os.environ.setdefault("GROQ_API_KEY", "test-key")
        chroma = patch("chromadb.PersistentClient", return_value=MagicMock())
        chroma.start()
        cls.addClassCleanup(chroma.stop)
        from backend import rag_pipeline
        cls.pipeline = rag_pipeline

    def match(self, texts_a, texts_b):
        def clauses(texts):
            return [SimpleNamespace(full_text=text, clause_type="other") for text in texts]
        return self.pipeline.match_document_clauses(clauses(texts_a), clauses(texts_b))

    def test_inserted_clause(self):
        pairs, a, b, _, _ = self.match(["Payment due monthly.", "Either party may terminate."],
                                        ["Payment due monthly.", "Notices by courier.", "Either party may terminate."])
        self.assertEqual(set(pairs), {(0, 0, True), (1, 2, True)})
        self.assertEqual((a, b), (set(), {1}))

    def test_removed_clause(self):
        pairs, a, b, _, _ = self.match(["Payment due monthly.", "Either party may terminate."],
                                        ["Either party may terminate."])
        self.assertEqual(pairs, [(1, 0, True)])
        self.assertEqual((a, b), ({0}, set()))

    def test_reordered_clauses(self):
        pairs, a, b, _, _ = self.match(["Payment due monthly.", "Notices by courier."],
                                        ["Notices by courier.", " payment  DUE monthly. "])
        self.assertEqual(set(pairs), {(0, 1, True), (1, 0, True)})
        self.assertFalse(a or b)

    def test_changed_amount(self):
        pairs, _, _, _, _ = self.match(["Payment is due within 30 days."], ["Payment is due within 60 days."])
        self.assertEqual(pairs, [(0, 0, False)])
        self.assertNotEqual(self.pipeline.normalize_clause_text("30.5 days"), self.pipeline.normalize_clause_text("305 days"))

    def test_negation_change(self):
        pairs, _, _, _, _ = self.match(["The vendor may disclose records."], ["The vendor may not disclose records."])
        self.assertEqual(pairs, [(0, 0, False)])

    def test_unrelated_clauses(self):
        pairs, a, b, uncertain_a, uncertain_b = self.match(["Fees are payable monthly."], ["Employees must wear safety equipment."])
        self.assertFalse(pairs or uncertain_a or uncertain_b)
        self.assertEqual((a, b), ({0}, {0}))

    def test_ambiguous_candidates_remain_unmatched(self):
        pairs, a, b, uncertain_a, uncertain_b = self.match(
            ["Payment is due within 30 days."],
            ["Payment is due within 40 days.", "Payment is due within 50 days."]
        )
        self.assertFalse(pairs)
        self.assertEqual((a, b), ({0}, {0, 1}))
        self.assertEqual((uncertain_a, uncertain_b), ({0}, {0, 1}))
