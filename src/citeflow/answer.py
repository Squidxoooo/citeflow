"""Generate short answers and map accepted spans back to physical pages."""

import math
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from citeflow.retrieval import Index, Method, Passage, tokens


@dataclass(frozen=True)
class Claim:
    text: str
    passage: Passage
    char_start: int
    char_end: int


def locate(text: str, prediction: str):
    parts = prediction.strip().strip('".').split()
    if not parts or " ".join(parts).casefold() in {
        "unknown",
        "unanswerable",
        "not enough information",
    }:
        return None
    return re.search(r"(?<!\w)" + r"\s+".join(map(re.escape, parts)) + r"(?!\w)", text, re.I)


def answer(index: Index, reader, question: str, method: Method = "hybrid", k: int = 5):
    hits = index.search(question, method, k)
    if not hits:
        return []
    query_words = set(tokens(question))
    names = {p.document_id: Path(p.source_filename).stem.casefold() for p in index.passages}
    named = {doc for doc, name in names.items() if name in query_words}
    broad = len(named) > 1 or bool(query_words & {"compare", "both", "papers", "libraries"})
    stop = set(
        "a an the of in on to for which what is are does do how where who was and or "
        "use using library libraries".split()
    )
    keywords = query_words - stop - set(names.values())
    weights = {
        t: math.log1p(len(index.passages) / (1 + len(index.postings.get(t, ())))) for t in keywords
    }
    candidates = []
    for hit in hits:
        p = hit.passage
        if named and p.document_id not in named:
            continue
        for sentence in re.split(
            r"(?<=[.!?])\s+(?=[A-Z])|\n-\n|\nSummary\n|\nReferences\n|\n• ", p.text
        ):
            if len(sentence.split()) >= 5 and (
                sentence[-1:] in ".!?)" or len(sentence.split()) > 12
            ):
                candidates.append((p, sentence))
    if not candidates:
        return []
    vectors = index.encoder.encode([question, *(s for _, s in candidates)])
    vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
    similarity = vectors[1:] @ vectors[0]
    lexical = np.array(
        [
            sum(weights.get(t, 0) for t in set(tokens(s))) / (sum(weights.values()) or 1)
            for _, s in candidates
        ]
    )
    relevance = similarity + 0.8 * lexical
    claims = []
    seen = set()
    tried = set()
    for i in np.argsort(-relevance, kind="stable"):
        p, context = candidates[i]
        if relevance[i] < 0.43 or len(tried) >= k:
            break
        if p.document_id in seen or (p.document_id, context) in tried:
            continue
        tried.add((p.document_id, context))
        prediction = reader.generate(question, " ".join(context.split()))
        span = locate(context, prediction)
        predicted_words = set(tokens(prediction))
        if span and len(prediction.strip()) >= 2 and predicted_words - query_words - stop:
            offset = p.char_start + p.text.index(context)
            claims.append(Claim(span.group(), p, offset + span.start(), offset + span.end()))
            seen.add(p.document_id)
        if len(claims) >= (2 if broad else 1):
            break
    return claims
