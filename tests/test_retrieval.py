import math

import numpy as np
import pytest

from citeflow.answer import locate
from citeflow.retrieval import Index, Passage, shortlist


def passage(key, text):
    return Passage(key, key, f"{key}.pdf", 1, 0, len(text), text)


class ToyEncoder:
    def encode(self, texts):
        return np.array(
            [[2.0, 0] if s in {"vehicle", "car"} else [0.0, 3] for s in texts], dtype="float32"
        )


def test_bm25_numeric_and_empty_vocab():
    index = Index([passage("a", "x x"), passage("b", "x y")])
    hits = index.search("x x", "bm25")
    assert [h.passage.chunk_id for h in hits] == ["a", "b"]
    assert hits[0].score == pytest.approx(math.log1p(0.5 / 2.5) * 2 * 2.2 / (2 + 1.2))
    assert index.search("unseen", "bm25") == []


def test_faiss_cosine_and_fusion_without_keyword_overlap():
    index = Index([passage("a", "car"), passage("b", "apple")], ToyEncoder())
    hits = index.search("vehicle", "dense", 5)
    assert [(h.passage.chunk_id, h.score) for h in hits] == [("a", 1.0), ("b", 0.0)]
    assert index.search("car", "hybrid", 1)[0].score == pytest.approx(2 / 61)


def test_empty_corpus_and_invalid_queries():
    index = Index([])
    assert index.search("question") == []
    for question, method, k in [(" ", "hybrid", 1), ("q", "dense", 0), ("q", "other", 1)]:
        with pytest.raises(ValueError):
            index.search(question, method, k)


def test_generated_quote_is_literal_and_maps_whitespace():
    text = "An α result in Paper\nOne, above 1.5 units."
    assert locate(text, "paper one").group() == "Paper\nOne"
    for claim in ("paper two", "resulting", "unknown", "", "1x5"):
        assert locate(text, claim) is None


def test_long_upload_shortlist_retains_interior_evidence_and_page_range():
    chunks = [passage(str(i), "background") for i in range(140)]
    chunks[57] = passage("57", "Specific survey finding")
    result = shortlist(chunks, "survey")
    assert 3 <= len(result) <= 48
    assert result[0] == chunks[0] and result[-1] == chunks[-1]
    assert chunks[57] in result
    assert shortlist(chunks, "paraphrase") == chunks
    assert shortlist(chunks[:65], "survey") == chunks[:65]


def test_chat_shortlist_preserves_range_and_falls_back_on_weak_matches():
    chunks = [passage(str(i), "background review") for i in range(150)]
    chunks[66] = passage("66", "rainfall review in the mountains")
    selected = shortlist(chunks, "rainfall review", chat=True)
    assert len(selected) <= 28
    assert chunks[66] in selected
    assert selected[0] == chunks[0] and selected[-1] == chunks[-1]
    assert shortlist(chunks, "other review", chat=True) == shortlist(chunks, "other review")
