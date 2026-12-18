"""Exercise the demo verifier with a real page and simulated API responses."""

import unittest
from pathlib import Path
from runpy import run_path

from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
check_demo = run_path(str(ROOT / "scripts/smoke_demo.py"))["check_demo"]


def fixture():
    pdf = PdfReader(ROOT / "evaluation/papers/hdbscan.pdf")
    text = pdf.pages[0].extract_text()
    start = text.index("GLOSH")
    claim = {
        "text": "GLOSH",
        "char_start": start,
        "char_end": start + 5,
        "passage": {"document_id": "demo", "source_filename": "hdbscan.pdf", "page_number": 1},
    }
    return {
        "/api/health": {"status": "ok"},
        "/api/ask": {"abstained": False, "claims": [claim]},
        "/api/library/demo/pages/1": {"page_number": 1, "text": text},
    }


class DemoCheckTests(unittest.TestCase):
    def setUp(self):
        self.demo = fixture()
        self.answer = self.demo["/api/ask"]
        self.claim = self.answer["claims"][0]

    def request(self, path, payload=None):
        return self.demo[path]

    def test_demo(self):
        self.assertIn("Verified GLOSH", check_demo(self.request))

    def test_shift(self):
        self.claim["char_start"] += 1
        self.assertRaisesRegex(ValueError, "highlight", check_demo, self.request)

    def test_bounds(self):
        self.claim["char_start"] = -1
        self.assertRaisesRegex(ValueError, "bounds", check_demo, self.request)

    def test_page(self):
        self.claim["passage"]["page_number"] = 2
        self.assertRaisesRegex(ValueError, "page 1", check_demo, self.request)

    def test_abstain(self):
        self.answer["abstained"] = True
        self.assertRaisesRegex(ValueError, "No answer", check_demo, self.request)
