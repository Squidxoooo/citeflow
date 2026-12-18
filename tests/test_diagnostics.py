"""Offline checks for the benchmark report."""

import json
import unittest
from pathlib import Path
from runpy import run_path

EVALUATION = Path(__file__).resolve().parents[1] / "evaluation"
MODULE = run_path(str(EVALUATION / "diagnose.py"))
classify = MODULE["classify"]


class DiagnosisTests(unittest.TestCase):
    def setUp(self):
        self.row = {
            "id": "example",
            "answerable": True,
            "claims": [{"text": "example"}],
            "citation_overlap": [True],
            "f1": [1],
            "retrieval": {"hybrid": {"ranks": [1]}},
        }

    def test_first_failing_stage(self):
        self.row["claims"] = []
        self.assertEqual(classify(self.row), "reader abstention")
        for rank in (None, 6):
            self.row["retrieval"]["hybrid"]["ranks"] = [1, rank]
            self.assertEqual(classify(self.row), "retrieval miss")

    def test_negative_control(self):
        self.row["answerable"] = False
        self.assertEqual(classify(self.row), "unexpected answer")
        self.row["claims"] = []
        self.assertEqual(classify(self.row), "correct abstention")

    def test_evidence_before_tokens(self):
        self.assertEqual(classify(self.row), "full token match")
        self.row["f1"] = [0.5]
        self.assertEqual(classify(self.row), "partial token match")
        self.row["f1"] = [1, 0]
        self.assertEqual(classify(self.row), "incomplete answer")
        self.row["citation_overlap"] = [False]
        self.assertEqual(classify(self.row), "citation miss")

    def test_rejects_missing_flags(self):
        self.row["citation_overlap"] = []
        self.assertRaises(ValueError, classify, self.row)

    def test_saved_reports(self):
        for filename in ("dev-results.json", "results.json"):
            data = json.loads((EVALUATION / filename).read_text(encoding="utf-8"))
            output = MODULE["report"](data)
            self.assertIn(f"{data['questions']} questions", output)
