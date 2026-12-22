"""Evidence, cross-paper discovery and upload boundaries for the research reader."""

import hashlib
from io import BytesIO
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pypdf import PdfWriter

from citeflow.api import MAX_MIB, create_app
from citeflow.chat import overview_reply
from citeflow.models import model_path
from citeflow.summary import summarize


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("CITEFLOW_LIBRARY", "bundled")
    with TestClient(create_app()) as session:
        yield session


def study():
    pages = [
        "Cover page\nAbstract\nWe study heat retention in urban gardens.\n"
        "1. Methods\nResearchers measured temperature in 50 plots across the city.",
        "2 Results\nShaded plots stayed 3 degrees cooler than open plots.\n"
        "Limitations\nThe team did not test the effect in winter.\n"
        "References\nAn unrelated review on heat in planetary atmospheres.",
    ]
    return {
        "pages": [{"page_number": i, "text": t} for i, t in enumerate(pages, 1)],
        "warnings": [],
        "document_id": "example",
        "source_filename": "gardens.pdf",
    }


def test_sections_keep_their_own_evidence_and_support_plain_questions():
    report = study()
    summary = summarize(report)
    sections = {s["kind"]: s["lines"] for s in summary["sections"]}
    assert set(sections) == {"purpose", "method", "results", "limits"}
    for prompt, kind in (
        ("How does it work?", "method"),
        ("What did they find?", "results"),
        ("What are the limitations?", "limits"),
    ):
        assert overview_reply(report, prompt, "") == sections[kind]
    assert overview_reply(report, "What did they find about birds?", "") is None
    for lines in sections.values():
        for line in lines:
            cite = line["source"]
            page = report["pages"][cite["page_number"] - 1]["text"]
            assert page[cite["char_start"] : cite["char_end"]] == cite["text"]
            assert "planetary" not in line["text"]


def test_unspecified_results_are_not_invented():
    report = study()
    report["pages"].pop()
    assert overview_reply(report, "What are the limitations?", "") == []
    assert overview_reply(report, "What were the main findings?", "") == []


def test_glossary_and_prompts_follow_the_paper(client):
    docs = client.get("/api/library").json()["documents"]
    doc = next(d for d in docs if d["metadata"]["paper"] == "hdbscan")
    data = client.get("/api/library/" + doc["document_id"] + "/summary").json()
    assert "epsilon" in {term["term"] for term in data["terms"]}
    assert "How does it work?" in data["prompts"]
    assert "What are the limitations?" not in data["prompts"]
    for prompt in data["prompts"]:
        response = client.post(
            "/api/chat", json={"document_id": doc["document_id"], "question": prompt}
        )
        assert response.json()["lines"]


@pytest.mark.skipif(not model_path("minilm").exists(), reason="Requires the pinned CPU models")
def test_discover_and_compare_exclude_open_paper_and_unrelated_uploads(client):
    prompt = {"question": "Bayesian statistics"}
    response = client.post("/api/related", json=prompt)
    assert response.headers["cache-control"] == "no-store"
    hits = response.json()["hits"]
    assert hits[0]["passage"]["source_filename"] == "arviz.pdf"
    ids = [h["passage"]["document_id"] for h in hits]
    assert len(ids) == len(set(ids))
    other = client.post("/api/related", json=prompt | {"document_id": ids[0]}).json()
    assert all(h["passage"]["document_id"] != ids[0] for h in other["hits"])
    invalid = prompt | {"temporary": {"filename": "private.pdf", "pages": ["my upload"]}}
    assert client.post("/api/related", json=invalid).status_code == 422


def test_large_upload_retains_hash_and_last_page(client, make_pdf):
    source = make_pdf(["Introductory evidence for a paper.", "Last page evidence."])
    writer = PdfWriter(clone_from=source)
    writer.add_attachment("appendix.txt", b"A" * (9 * 1024**2))
    output = BytesIO()
    writer.write(output)
    content = output.getvalue()
    assert 8 * 1024**2 < len(content) < MAX_MIB * 1024**2
    result = client.post(
        "/api/summarize?include_pages=true", files={"file": ("study.pdf", content)}
    )
    assert result.status_code == 200
    assert "Last page" in result.json()["pages"][-1]
    assert result.json()["document_id"] == hashlib.sha256(content).hexdigest()


def test_upload_limits_before_and_during_extraction(client, make_pdf, monkeypatch):
    data = Path("evaluation/papers/umap.pdf").read_bytes()
    upload = {"file": ("test.pdf", data)}
    with monkeypatch.context() as m:
        m.setattr("citeflow.api.MAX_MIB", 0)
        assert client.post("/api/summarize", files=upload).status_code == 413
    with monkeypatch.context() as m:
        m.setattr("citeflow.api.MAX_TEXT", 100)
        res = client.post("/api/summarize", files=upload)
        assert res.status_code == 413 and "characters" in res.json()["detail"]
    pdf = make_pdf(["Page text."] * 501)
    res = client.post("/api/summarize", files={"file": ("long.pdf", pdf.read_bytes())})
    assert res.status_code == 413 and "500 pages" in res.json()["detail"]


def test_editorial_distinguishes_sample_size_from_success_and_ignores_disclosures():
    report = study()
    report["pages"] = [
        {
            "page_number": 1,
            "text": (
                "The result is a change in how these devices are used. "
                "Nevertheless, it can give convincing output. "
                "We investigate whether Sparrow can recognize bird calls."
            ),
        },
        {
            "page_number": 2,
            "text": (
                "The second is a separate oral exam. "
                "The researchers gave Sparrow 30 recordings. "
                "The analysis showed that Sparrow was correct 80% of the time (24/30)."
                "\nDeclarations\nThe authors received financial support from a publisher."
            ),
        },
    ]
    summary = summarize(report)
    assert "Sparrow" in summary["overview"]["text"]
    assert not any("publisher" in line["text"] for s in summary["sections"] for line in s["lines"])
    for q in ("How many did Sparrow get right?", "What was Sparrow’s accuracy?"):
        answer = overview_reply(report, q, "")[0]
        assert "24 of 30" in answer["text"] and "80%" in answer["text"]
        assert answer["source"]["page_number"] == 2
    assert overview_reply(report, "What was Hawk’s accuracy?", "") == []
    assert "30 recordings" in overview_reply(report, "How did they test Sparrow?", "")[0]["text"]


def test_real_title_and_source_survive_a_numeric_filename(client):
    data = Path("evaluation/papers/hdbscan.pdf").read_bytes()
    response = client.post("/api/summarize", files={"file": ("000234.pdf", data)})
    assert "clustering" in response.json()["metadata"]["title"]
    assert response.json()["source_filename"] == "000234.pdf"
