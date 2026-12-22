"""The active paper must never fall back to the rest of the library."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from citeflow.api import create_app
from citeflow.models import model_path


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("CITEFLOW_LIBRARY", "bundled")
    with TestClient(create_app()) as c:
        yield c


def test_reject_ambiguous_or_invalid_scope(client):
    question = {"question": "Where?"}
    paper = {"filename": "doc.pdf", "pages": ["Valid text."]}
    for invalid in [
        {"document_id": ""},
        {"document_id": "a" * 64, "temporary": paper},
        {"temporary": {**paper, "pages": [" ", ""]}},
        {"temporary": {**paper, "pages": ["x"] * 501}},
        {"temporary": {**paper, "pages": ["x" * 1_000_001]}},
        {"document": "unknown"},
    ]:
        assert client.post("/api/search", json=question | invalid).status_code == 422
    missing = {"document_id": "a" * 64}
    assert client.post("/api/ask", json=question | missing).status_code == 404


@pytest.mark.skipif(not model_path("minilm").exists(), reason="Requires the pinned CPU models")
def test_isolated_temp_and_saved_queries(client, make_pdf):
    before = client.get("/api/library").json()
    docs = {doc["filename"]: doc["document_id"] for doc in before["documents"]}
    pdf = make_pdf([None, "The unique project codename is heliotrope."])
    response = client.post(
        "/api/summarize?include_pages=true", files={"file": ("hdbscan.pdf", pdf.read_bytes())}
    )
    assert response.headers["cache-control"] == "no-store"
    summary = response.json()
    assert summary["pages"][0] == ""
    temp = {"temporary": {"filename": "hdbscan.pdf", "pages": summary["pages"]}}
    term = {"question": "heliotrope", "method": "bm25"}
    hit = client.post("/api/search", json=term | temp).json()["hits"][0]["passage"]
    assert hit["document_id"] == "temporary" and hit["page_number"] == 2
    assert summary["pages"][1][hit["char_start"] : hit["char_end"]] == hit["text"]
    query = {"question": "GLOSH", "method": "bm25"}
    assert not client.post("/api/search", json=query | temp).json()["hits"]
    umap = {"document_id": docs["umap.pdf"]}
    assert not client.post("/api/search", json=query | umap).json()["hits"]
    assert client.post("/api/search", json=query).json()["hits"]
    assert not client.post("/api/search", json=term).json()["hits"]

    # Check both modes against an actual answer, including page-local evidence.
    original = Path("evaluation/papers/hdbscan.pdf").read_bytes()
    pages = client.post(
        "/api/summarize?include_pages=true", files={"file": ("hdbscan.pdf", original)}
    ).json()["pages"]
    for scope, expected in [
        ({"document_id": docs["hdbscan.pdf"]}, docs["hdbscan.pdf"]),
        ({"temporary": {"filename": "hdbscan.pdf", "pages": pages}}, "temporary"),
    ]:
        prompt = {"question": "Which outlier detector does the hdbscan library support?"}
        result = client.post("/api/ask", json=prompt | scope)
        assert result.headers["cache-control"] == "no-store"
        claim = result.json()["claims"][0]
        assert claim["passage"]["document_id"] == expected
        page = pages[claim["passage"]["page_number"] - 1]
        assert page[claim["char_start"] : claim["char_end"]] == claim["text"] == "GLOSH"
    assert client.get("/api/library").json() == before
