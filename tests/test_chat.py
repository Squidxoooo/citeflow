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


def test_follow_up_resolves_an_option_from_the_cited_sentence(client):
    listing = (
        "Orchid comes in three sizes: Max for research, Base for large teams, "
        "and Mini for on-device applications."
    )
    scope = {"temporary": {"filename": "orchid.pdf", "pages": ["Introduction", listing]}}
    question = "What are the different sizes of Orchid?"
    first = client.post("/api/chat", json=scope | {"question": question}).json()
    source = first["lines"][0]["source"]
    assert source["text"] == listing
    assert source["page_number"] == 2
    anchor = {k: source[k] for k in ("page_number", "char_start", "char_end")}
    context = scope | {"previous": question, "anchors": [anchor]}
    reply = client.post(
        "/api/chat", json=context | {"question": "Which one runs on a phone?"}
    ).json()
    answer = reply["lines"][0]
    assert answer["source"] == source
    assert answer["focus"] == "Mini"
    assert "directly on a device" in answer["text"]
    assert "Max" not in answer["text"]
    negative = client.post(
        "/api/chat", json=context | {"question": "Which one is not for research?"}
    ).json()
    assert negative["abstained"]
    extra = context | {"question": "Simpler", "anchors": [source]}
    assert client.post("/api/chat", json=extra).status_code == 422
    assert client.post("/api/chat", json=extra | {"anchors": [anchor] * 4}).status_code == 422


def test_follow_up_does_not_use_a_clipped_quote_or_other_page():
    from citeflow.api import SourceRef
    from citeflow.conversation import direct_reply

    text = "We did not find any improvement."
    refs = [
        SourceRef(page_number=1, char_start=11, char_end=len(text)),
        SourceRef(page_number=2, char_start=0, char_end=len(text)),
    ]
    pages = [{"page_number": 1, "text": text}]
    assert direct_reply(pages, "explain that more simply", refs) is None


def test_answers_keep_numbers_and_separate_glossary_from_the_paper(client):
    pages = [
        "We introduce Willow, a multimodal model for comparing image captions. "
        "Our most capable model, Willow Large, achieves new state-of-the-art "
        "results in 12 of 16 benchmarks we report on."
    ]
    scope = {"temporary": {"filename": "willow.pdf", "pages": pages}}

    def ask(question):
        return client.post("/api/chat", json=scope | {"question": question}).json()

    definition = ask("What is Willow in simple words?")["lines"][0]
    assert definition["text"].startswith("Willow is a")
    assert definition["source"]["text"].startswith("We introduce")
    term = ask("What does multimodal mean?")["lines"][0]
    assert term["glossary"] and "multimodal" in term["source"]["text"]
    assert ask("What is self-attention?")["abstained"]
    result = ask("What was the main finding?")
    assert "12 of 16" in result["lines"][0]["text"]
    assert "12 out of 16" in result["simpler"][0]["text"]
    assert result["simpler"][0]["source"] == result["lines"][0]["source"]


def test_selection_explanation_and_limits(client):
    original = (
        "This allows HDBSCAN to find clusters of varying densities (unlike DBSCAN), "
        "and be more robust to parameter selection."
    )
    res = client.post("/api/passage", json={"text": original})
    assert res.headers["cache-control"] == "no-store"
    result = res.json()
    assert "dense and spread-out groups" in result["simple"]
    assert "HDBSCAN" in [t["term"] for t in result["terms"]]
    for invalid in [{"text": "  "}, {"text": "x" * 3001}, {"text": original, "notes": "personal"}]:
        assert client.post("/api/passage", json=invalid).status_code == 422
    for selected in [
        "We find that the model may not reach 84.3% accuracy.",
        "We observed a decline in 8 of 12 groups, including 2 of 4 test groups.",
    ]:
        simple = client.post("/api/passage", json={"text": selected}).json()["simple"]
        assert not simple or ("may not reach 84.3%" in simple or "2 of 4" in simple)


def test_column_ambiguity_links_to_source_instead_of_guessing(client):
    header = "Orchid\nMax\nOrchid\nMini\nEXAM\nTest set\n90.1%\nsampled\n82.3%\n5-shot\n75%\n5-shot"
    payload = {"temporary": {"filename": "paper.pdf", "pages": ["Introduction", header]}}
    for q in [
        "What was Orchid Max’s 5-shot accuracy on EXAM?",
        "Why does Orchid Max have two different EXAM scores?",
    ]:
        reply = client.post("/api/chat", json=payload | {"question": q}).json()
        assert reply == {"abstained": True, "lines": [], "tablePage": 2}


@pytest.mark.skipif(not model_path("minilm").exists(), reason="Requires the pinned CPU models")
def test_unknown_use_cases_and_unrelated_topics(client):
    docs = {d["filename"]: d["document_id"] for d in client.get("/api/library").json()["documents"]}
    for name, question in [
        ("hdbscan.pdf", "Is HDBSCAN faster than DBSCAN?"),
        ("hdbscan.pdf", "Can HDBSCAN predict heart disease?"),
        ("corner.pdf", "Does corner.py work for real-time video?"),
    ]:
        result = client.post(
            "/api/chat", json={"document_id": docs[name], "question": question}
        ).json()
        assert result["abstained"] and not result["lines"]
    for topic in ["multimodal large language models", "quantum computing", "climate change"]:
        assert not client.post("/api/related", json={"question": topic}).json()["hits"]
    for topic in ["Bayesian analysis", "cluster stability", "Monte Carlo"]:
        assert client.post("/api/related", json={"question": topic}).json()["hits"]


def test_implementation_answer_needs_the_request_in_context(client):
    docs = client.get("/api/library").json()["documents"]
    paper = next(d for d in docs if d["filename"] == "arviz.pdf")
    payload = {
        "document_id": paper["document_id"],
        "question": "Which data structure implements ArviZ's serialization functionality?",
    }
    reply = client.post("/api/chat", json=payload).json()["lines"][0]
    assert "InferenceData" in reply["text"] and "InferenceData" in reply["source"]["text"]
    assert reply["source"]["page_number"] == 2


def test_passage_questions_use_the_selection_even_across_partial_sentences(client):
    # Dragging one line on page 1 of the bundled clustering paper cuts two sentences.
    text = (
        "stability over epsilon. This allows HDBSCAN to find clusters of varying densities (unlike"
    )
    aid = client.post("/api/passage", json={"text": text}).json()
    assert not aid["simple"]
    for q in ("What is epsilon?", "Define epsilon", "What does epsilon mean?"):
        result = client.post("/api/passage", json={"text": text, "question": q})
        assert result.headers["cache-control"] == "no-store"
        line = result.json()["lines"][0]
        assert line["glossary"] and "neighbors" in line["text"]
        assert "source" not in line
    absent = client.post("/api/passage", json={"text": text, "question": "What is fine tuning?"})
    assert absent.json() == {"lines": []}
    selected = client.post("/api/passage", json={"text": "UMAP", "question": "What is UMAP?"})
    assert selected.json()["lines"][0]["glossary"]
    invalid = client.post("/api/passage", json={"text": "UMAP", "question": "   "})
    assert invalid.status_code == 422


def test_passage_reader_only_has_the_selected_words(client):
    text = "We trained the models for 12 hours using the same dataset."
    result = client.post(
        "/api/passage", json={"text": text, "question": "How long did training take?"}
    )
    assert "12 hours" in result.json()["lines"][0]["text"]


@pytest.mark.parametrize(
    "question",
    [
        "Hey, can you explain this paper to me in simple terms?",
        "What problem are the authors trying to solve?",
        "Give me the key takeaways in bullet points.",
        "What should I remember from this paper?",
    ],
)
def test_casual_overview_questions_keep_the_subject(question):
    assert "RiverWatch" in overview_reply(REPORT, question, "")[0]["text"]
    assert overview_reply(REPORT, "Can you explain how the sensor failed to me?", "") is None


def test_casual_research_questions_keep_scopes_separate():
    report = {
        **REPORT,
        "pages": [
            {
                "page_number": 1,
                "text": (
                    "Abstract\nWe study changes in water quality in city reservoirs.\n"
                    "The major limitation of previous studies is their short duration.\n"
                    "Methods\nWe tested the sensor on 300 samples from three reservoirs.\n"
                    "Results\nWe found that pollution increased in all three reservoirs."
                ),
            }
        ],
    }
    assert "300 samples" in overview_reply(report, "How did they test their idea?", "")[0]["text"]
    assert "increased" in overview_reply(report, "So what did they actually find?", "")[0]["text"]
    assert overview_reply(report, "What are the limitations of this paper?", "") == []
    assert overview_reply(report, "What did they find about the capital?", "") is None


def test_context_followups_require_intact_precise_evidence(client):
    start = "Training used the City corpus and the Coast corpus."
    next_line = "The Coast corpus excludes all tables and diagrams."
    page = f"{start} {next_line}\n\nThe Coast is also a newspaper."
    temp = {"temporary": {"filename": "paper.pdf", "pages": [page]}}
    ref = dict(page_number=1, char_start=0, char_end=len(start))

    def follow(question, anchor):
        return client.post(
            "/api/chat", json={**temp, "question": question, "anchors": [anchor]}
        ).json()

    assert follow("Which page?", ref)["lines"][0]["text"] == start
    assert follow("Tell me more", ref)["lines"][0]["text"] == next_line
    assert not follow(
        "More", {**ref, "char_start": len(start) + 1, "char_end": len(start) + 1 + len(next_line)}
    )["lines"]
    assert not follow("Where does the paper say that?", {**ref, "char_start": 1})["lines"]


def test_plain_explanation_retains_quantities_and_citation():
    from citeflow.conversation import simpler_reply

    original = "For the training corpus we use News (500 articles) and Books (200 novels)."
    evidence = {"text": original, "page_number": 4, "char_start": 0, "char_end": len(original)}
    result = simpler_reply([{"text": original, "source": evidence}])
    assert (
        result[0]["text"]
        == "The researchers used News (500 articles) and Books (200 novels) for training."
    )
    assert result[0]["source"] == evidence


def test_ask_uses_opening_contribution_and_own_findings():
    from citeflow.chat import _contributions
    from citeflow.paper_text import line, sentences

    first = "We introduce a collection of field recordings of birds for coastal research."
    result = "Our results show that the population grew during the observation period."
    intro = first + " " + result
    pages = [
        {"page_number": 1, "text": intro},
        {"page_number": 2, "text": "To understand diversity, we analyze nearby coastal sites."},
        {"page_number": 3, "text": "Previous studies reported a decrease in population."},
    ]
    records = [line(s) for s in sentences(pages)]
    brief = {
        "overview": records[2],
        "sections": [{"kind": "results", "lines": [records[3]]}],
    }
    lead, found = _contributions(brief, pages)
    assert lead[0]["source"]["text"] == first
    assert found[0]["source"]["text"] == result
    assert len(found) == 1
