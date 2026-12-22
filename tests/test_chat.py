"""Verify that readable text always has a source in the selected document."""

import pytest
from fastapi.testclient import TestClient

from citeflow.api import create_app
from citeflow.chat import overview_reply
from citeflow.models import model_path
from citeflow.summary import summarize


@pytest.fixture()
def client(monkeypatch):
    monkeypatch.setenv("CITEFLOW_LIBRARY", "bundled")
    with TestClient(create_app()) as session:
        yield session


PAGES = [
    "A short report\nOverview\n\nRiverWatch helps volunteers monitor water quality [1].",
    "RiverWatch Page 2 SECTION 2 Overview of features. FEATURE WHAT IT DOES "
    "1. Sampling Log Shows the collection time and location of each sample. "
    "2. Mapping Tool Displays changes in water quality across neigh-\nborhoods. "
    "3. Shared Inbox Sends alerts when pollution exceeds the weekly average.\n"
    "References\nMore papers about water quality.",
]
REPORT = {
    "document_id": "temporary",
    "source_filename": "study.pdf",
    "pages": [{"page_number": n, "text": text} for n, text in enumerate(PAGES, 1)],
    "warnings": [],
}


def test_brief_clean_bounded_and_faithful():
    brief = summarize(REPORT)
    assert brief["overview"]["text"] == "RiverWatch helps volunteers monitor water quality."
    assert 1 <= len(brief["points"]) <= 3
    lines = [brief["overview"], *brief["points"]]
    assert sum(len(item["text"].split()) for item in lines) <= 82
    assert "neighborhoods" in " ".join(item["text"] for item in lines)
    for item in lines:
        assert not any(
            s in item["text"] for s in ["[1]", "SECTION", "Page 2", "References", "WHAT IT DOES"]
        )
        source = item["source"]
        page = PAGES[source["page_number"] - 1]
        assert page[source["char_start"] : source["char_end"]] == source["text"]


@pytest.mark.parametrize(
    "question",
    [
        "what is this pdf explaining",
        "What’s this about?",
        "Can you summarize this document?",
        "Explain this in plain English",
        "What is the main idea of this paper?",
    ],
)
def test_broad_questions_and_continuation(client, question):
    temp = {"temporary": {"filename": "hdbscan.pdf", "pages": PAGES}}
    response = client.post("/api/chat", json={**temp, "question": question})
    assert response.headers["cache-control"] == "no-store"
    result = response.json()
    assert not result["abstained"]
    assert "RiverWatch" in result["lines"][0]["text"]
    continuation = client.post(
        "/api/chat", json={**temp, "question": "Tell me more", "previous": question}
    ).json()
    assert continuation["lines"]
    assert all(item not in result["lines"] for item in continuation["lines"])


def test_avoid_turning_specific_questions_into_generic_summaries():
    assert overview_reply(REPORT, "What does this paper say about funding?", "") is None
    assert overview_reply(REPORT, "Summarize the cost of equipment", "") is None


def test_chat_requires_a_single_document(client):
    prompt = {"question": "What is this about?"}
    temp = {"temporary": {"filename": "sample.pdf", "pages": PAGES}}
    missing = {"document_id": "c" * 64}
    assert client.post("/api/chat", json=prompt).status_code == 422
    assert client.post("/api/chat", json=prompt | missing).status_code == 404
    assert client.post("/api/chat", json=prompt | missing | temp).status_code == 422
    assert client.post("/api/chat", json=prompt | temp | {"previous": "z" * 501}).status_code == 422


@pytest.mark.skipif(not model_path("minilm").exists(), reason="Requires the pinned CPU models")
def test_single_document_semantic_answer_and_unknowns(client):
    docs = client.get("/api/library").json()["documents"]
    doc = next(d for d in docs if d["filename"] == "hdbscan.pdf")
    scope = {"document_id": doc["document_id"]}
    q = "Which outlier detector does the hdbscan library support?"
    result = client.post("/api/chat", json=scope | {"question": q}).json()
    source = result["lines"][0]["source"]
    assert "GLOSH" in source["text"]
    assert source["page_number"] == 1
    temp = {
        "temporary": {
            "filename": "hdbscan.pdf",
            "pages": [
                "The project provides a shared dashboard with appointments "
                "and medication schedules."
            ],
        }
    }
    answer = client.post(
        "/api/chat", json=temp | {"question": "Where can I see upcoming visits?"}
    ).json()
    assert "appointments" in answer["lines"][0]["text"]
    for request in [temp | {"question": q}, scope | {"question": "How much does this cost?"}]:
        result = client.post("/api/chat", json=request).json()
        assert result == {"abstained": True, "lines": []}
