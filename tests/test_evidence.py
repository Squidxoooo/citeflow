from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from citeflow.api import create_app
from citeflow.evidence import find_evidence, paragraphs, preview
from citeflow.models import model_path


def test_preview_skips_fragments_but_keeps_measurements_and_negation():
    raw = "results. The exper-\niment did not reduce cost by 5%."
    assert preview("Did cost fall?", raw) == "The experiment did not reduce cost by 5%."


def test_paragraph_boundaries_include_long_pages():
    text = " \n" + "Some long content without a paragraph break. " * 420 + "\n\n" + "x" * 2000
    spans = list(paragraphs([{"text": text, "page_number": 11}]))
    assert len(spans) > 10
    for span in spans:
        assert span.page_number == 11
        assert text[span.char_start : span.char_end] == span.text
        assert len(span.text) <= 900


def test_related_passages_bounded_ranked_unique_and_traceable():
    texts = [f"The test {i} measured the distance to a nearby school." for i in range(30)]
    pages = [{"text": text, "page_number": n} for n, text in enumerate(texts + texts, 1)]

    def scores(question, candidates):
        assert question == "distance"
        assert len(candidates) == 12
        return list(range(12))

    lines = find_evidence(pages, "distance", SimpleNamespace(scores=scores))
    assert len(lines) == 3
    assert [item["text"] for item in lines] == list(reversed(texts[9:12]))
    assert find_evidence(pages, "unrelated", None) == []
    assert find_evidence(pages[:1], "school", SimpleNamespace(scores=lambda q, t: [-9])) == []


@pytest.mark.skipif(not model_path("reranker/model.onnx").exists(), reason="Download CPU models")
def test_evidence_api_cites_single_paper_and_does_not_reuse_private_text(monkeypatch):
    monkeypatch.setenv("CITEFLOW_LIBRARY", "bundled")
    q = "Which city has the most bike lanes?"
    text = "In this survey, York has the most bike lanes, with 151 miles."
    with TestClient(create_app()) as client:

        def query(page):
            return client.post(
                "/api/evidence",
                json={
                    "question": q,
                    "temporary": {"filename": "study.pdf", "pages": ["Title", page]},
                },
            )

        response = query("  " + text)
        assert response.headers["cache-control"] == "no-store"
        assert response.json()["lines"][0]["source"] == {
            "text": text,
            "page_number": 2,
            "char_start": 2,
            "char_end": len(text) + 2,
        }
        assert (
            query("An unrelated experiment involving sunlight and solar panel performance.").json()[
                "lines"
            ]
            == []
        )
        assert client.post("/api/evidence", json={"question": q}).status_code == 422
