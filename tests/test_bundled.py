"""Verify the public demo independently of the local PostgreSQL workspace."""

import hashlib
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from citeflow.api import create_app
from citeflow.bundled import BundledLibrary
from citeflow.ingest import IngestionError


def test_public_library(monkeypatch, make_pdf):
    monkeypatch.setenv("CITEFLOW_LIBRARY", "bundled")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    # Enabling uploads alone must not turn a public deployment into a writable one.
    monkeypatch.setenv("CITEFLOW_UPLOADS", "1")
    with TestClient(create_app()) as client:
        assert client.get("/api/health").json()["status"] == "ok"
        before = client.get("/api/library").json()
        assert before["uploads_enabled"] is False
        assert len(before["documents"]) == 5
        assert sum(d["passages"] for d in before["documents"]) == 31
        for doc in before["documents"]:
            url = "/api/library/" + doc["document_id"]
            data = client.get(url + "/pdf").content
            assert hashlib.sha256(data).hexdigest() == doc["document_id"]
            assert client.get(url + "/pages/0").status_code == 404
            assert client.get(f"{url}/pages/{doc['pages'] + 1}").status_code == 404
            summary = client.get(url + "/summary").json()
            assert summary["excerpts"]
            for excerpt in summary["excerpts"]:
                text = client.get(f"{url}/pages/{excerpt['page_number']}").json()["text"]
                assert text[excerpt["char_start"] : excerpt["char_end"]] == excerpt["text"]
        for path in ("summary", "pdf", "pages/1"):
            assert client.get("/api/library/unknown/" + path).status_code == 404
        pdf = make_pdf(["An example paper with temporary text for analysis."])
        files = {"file": ("temporary.pdf", pdf.read_bytes(), "application/pdf")}
        assert client.post("/api/library", files=files).status_code == 403
        assert client.post("/api/summarize", files=files).json()["excerpts"]
        assert client.get("/api/library").json() == before
        assert client.get("/api/evaluation").json()["split"] == "test"


def test_verify_manifest(tmp_path):
    root = tmp_path / "papers"
    root.mkdir()
    (root / "demo.pdf").write_bytes(b"not the pinned paper")
    manifest = tmp_path / "papers.json"
    manifest.write_text(json.dumps([{"paper": "demo", "sha256": "0" * 64}]))
    with pytest.raises(IngestionError, match="Unexpected"):
        BundledLibrary(tmp_path)
    manifest.write_text("[]")
    with pytest.raises(IngestionError, match="empty"):
        BundledLibrary(tmp_path)


def test_public_passage_offsets():
    library = BundledLibrary(Path("evaluation"))
    ids = [row["document_id"] for row in library.documents()]
    passages = library.passages(ids)
    assert passages
    for p in passages:
        page = library.page(p.document_id, p.page_number)
        assert page["text"][p.char_start : p.char_end] == p.text
