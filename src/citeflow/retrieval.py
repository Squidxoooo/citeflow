"""Rank immutable, page-local passages using BM25, cosine similarity or rank fusion."""

import math
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Literal, Protocol

import faiss
import numpy as np

Method = Literal["bm25", "dense", "hybrid"]


def tokens(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", text.casefold(), re.UNICODE)


@dataclass(frozen=True)
class Passage:
    chunk_id: str
    document_id: str
    source_filename: str
    page_number: int
    char_start: int
    char_end: int
    text: str

    @classmethod
    def from_report(cls, report: dict) -> list["Passage"]:
        return [
            cls(source_filename=report["source_filename"], **chunk) for chunk in report["chunks"]
        ]


@dataclass(frozen=True)
class Hit:
    passage: Passage
    score: float


class Encoder(Protocol):
    def encode(self, texts: list[str]) -> np.ndarray: ...


class Index:
    def __init__(
        self, passages: list[Passage], encoder: Encoder | None = None, *, embed_passages=True
    ):
        self.passages = sorted(passages, key=lambda p: p.chunk_id)
        self.encoder = encoder
        self.postings = defaultdict(list)
        self.lengths = []
        for i, passage in enumerate(self.passages):
            terms = tokens(passage.text)
            self.lengths.append(len(terms))
            for term, frequency in Counter(terms).items():
                self.postings[term].append((i, frequency))
        self.mean_length = sum(self.lengths) / max(1, len(passages)) or 1
        self.vectors = None
        if encoder and passages and embed_passages:
            vectors = self._embed([p.text for p in self.passages])
            self.vectors = faiss.IndexFlatIP(vectors.shape[1])
            self.vectors.add(vectors)

    def _embed(self, texts):
        vectors = np.ascontiguousarray(self.encoder.encode(texts), dtype="float32")
        faiss.normalize_L2(vectors)
        return vectors

    def _bm25(self, question):
        scores = Counter()
        for term in sorted(set(tokens(question))):
            postings = self.postings.get(term, [])
            df = len(postings)
            idf = math.log1p((len(self.passages) - df + 0.5) / (df + 0.5))
            for i, tf in postings:
                length = 0.25 + 0.75 * self.lengths[i] / self.mean_length
                scores[i] += idf * tf * 2.2 / (tf + 1.2 * length)
        return sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))

    def search(self, question: str, method: Method = "hybrid", k: int = 5) -> list[Hit]:
        if not question.strip() or k < 1 or method not in ("bm25", "dense", "hybrid"):
            raise ValueError("Provide a question, a supported retrieval method and a positive k.")
        if not self.passages:
            return []
        if method == "bm25":
            ranking = self._bm25(question)
        else:
            if self.vectors is None:
                raise ValueError("Dense retrieval requires an encoder.")
            depth = min(len(self.passages), max(30, k))
            scores, indices = self.vectors.search(self._embed([question]), depth)
            ranking = sorted(
                zip(indices[0].tolist(), scores[0].tolist()), key=lambda x: (-x[1], x[0])
            )
            if method == "hybrid":
                fused = Counter()
                for ranks in (ranking, self._bm25(question)[:depth]):
                    for rank, (i, _) in enumerate(ranks, 1):
                        fused[i] += 1 / (60 + rank)
                ranking = sorted(fused.items(), key=lambda pair: (-pair[1], pair[0]))
        return [Hit(self.passages[i], float(score)) for i, score in ranking[:k]]


def shortlist(passages: list[Passage], question: str, *, chat: bool = False) -> list[Passage]:
    """Limit per-request encoding on long, temporary papers.

    Keep the strongest lexical hits plus coverage throughout the paper. If no
    words match at all, leave full semantic retrieval available.
    """
    if len(passages) <= 80:
        return passages
    hits = Index(passages).search(question, "bm25", 32)
    if not hits:
        return passages
    # Chat also reranks sentences. When the query has distinctive anchors,
    # spend fewer CPU passes embedding entire windows. Keep uniform coverage.
    anchors = {word for word in tokens(question) if len(word) >= 4} - {
        "which",
        "what",
        "this",
        "that",
        "paper",
        "does",
        "were",
        "have",
        "about",
        "from",
    }
    if chat and any(len(anchors.intersection(tokens(h.passage.text))) >= 2 for h in hits[:3]):
        hits = hits[:12]
    selected = {hit.passage.chunk_id for hit in hits}
    # Uniform samples include both the first and last passage.
    selected.update(passages[(len(passages) - 1) * i // 15].chunk_id for i in range(16))
    return [p for p in passages if p.chunk_id in selected]
