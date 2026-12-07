"""End-to-end integration test against a unique schema in a real PostgreSQL database."""

import hashlib
import os
from uuid import uuid4

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg import sql
from psycopg.conninfo import make_conninfo

from citeflow.api import create_app


@pytest.fixture
def database(monkeypatch):
    url = os.getenv("CITEFLOW_TEST_DATABASE_URL")
    if not url:
        pytest.skip("Set CITEFLOW_TEST_DATABASE_URL for the PostgreSQL integration suite.")
    name = "test_citeflow_" + uuid4().hex
    with psycopg.connect(url, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE SCHEMA {}").format(sql.Identifier(name)))
        monkeypatch.setenv("DATABASE_URL", make_conninfo(url, options=f"-c search_path={name}"))
        try:
            yield
        finally:
            conn.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(sql.Identifier(name)))


def test_import_search_cite_and_reopen(database, make_pdf, monkeypatch):
    monkeypatch.setenv("CITEFLOW_UPLOADS", "1")
    monkeypatch.setenv("CITEFLOW_SEED", "1")
    with TestClient(create_app()) as client:
        docs = client.get("/api/library").json()["documents"]
        assert len(docs) == 5
        result = client.post(
            "/api/ask",
            json={"question": "Which outlier detector does the hdbscan library support?"},
        ).json()
        assert not result["abstained"]
        claim = result["claims"][0]
        assert claim["text"] == "GLOSH"
        p = claim["passage"]
        page = client.get(f"/api/library/{p['document_id']}/pages/{p['page_number']}").json()
        assert page["text"][claim["char_start"] : claim["char_end"]] == claim["text"]
        pdf = make_pdf(["The unique provenance sentinel is heliotrope.", None])

        def upload():
            return client.post(
                "/api/library", files={"file": ("test.pdf", pdf.read_bytes(), "application/pdf")}
            ).json()

        saved = upload()
        assert saved["inserted"] and saved["status"] == "needs_review"
        assert not upload()["inserted"]
        hits = client.post("/api/search", json={"question": "heliotrope", "method": "bm25"}).json()[
            "hits"
        ]
        assert hits[0]["passage"]["document_id"] == saved["document_id"]
        assert client.post("/api/search", json={"question": " "}).status_code == 422
        assert client.post("/api/search", json={"question": "abc", "k": 0}).status_code == 422
        assert client.get("/api/library/missing/pages/1").status_code == 404
        assert client.get("/api/evaluation").json()["split"] == "test"
        assert (
            client.post("/api/library", files={"file": ("not.pdf", b"incorrect")}).status_code
            == 422
        )
    monkeypatch.setenv("CITEFLOW_UPLOADS", "0")
    with TestClient(create_app()) as client:
        assert len(client.get("/api/library").json()["documents"]) == 6
        original = client.get(f"/api/library/{saved['document_id']}/pdf").content
        assert hashlib.sha256(original).hexdigest() == saved["document_id"]
        assert client.post("/api/library", files={"file": ("x.pdf", b"x")}).status_code == 403

        before = client.get("/api/library").json()
        sample = make_pdf(
            ["We compare two topic extraction methods.", "The diverse summary covers both topics."]
        )
        response = client.post(
            "/api/summarize", files={"file": ("sample.pdf", sample.read_bytes())}
        )
        assert response.status_code == 200
        summary = response.json()
        assert {e["page_number"] for e in summary["excerpts"]} == {1, 2}
        assert client.get("/api/library").json() == before
        stored = client.get(f"/api/library/{saved['document_id']}/summary").json()
        assert stored["excerpts"][0]["text"] == "The unique provenance sentinel is heliotrope."
        assert client.get("/api/library/unknown/summary").status_code == 404
        assert (
            client.post("/api/summarize", files={"file": ("missing.txt", b"x")}).status_code == 422
        )
