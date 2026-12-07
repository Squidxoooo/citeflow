"""Extract a short, non-redundant overview while preserving page-local evidence."""

import math
import re
from collections import Counter
from dataclasses import asdict, dataclass

from citeflow.retrieval import tokens

STOP = set(
    "a an and are as at be been by can for from has have in into is it its of on or "
    "our that the their these this to was we were which will with".split()
)
BODY = re.compile(r"(?im)^\s*(?:\d+[.\s]+)?(?:abstract|summary|introduction)\s*[:.]?\s*$")
REFERENCES = re.compile(r"(?im)^\s*(?:\d+[.\s]+)?(?:references|bibliography)\s*$")
BOUNDARY = re.compile(r"(?<=[.!?])\s+(?=[A-Za-z“\"(])|\n\s*\n|\n[-•]\s*\n?")
FOOTER = re.compile(r"(?im)^.{0,100}\(\d{4}\)\. [^\n]*Journal of Open Source Software")


@dataclass(frozen=True)
class Excerpt:
    page_number: int
    char_start: int
    char_end: int
    text: str


def _sentences(pages):
    for page in pages:
        text = page["text"]
        start = 0
        if page["page_number"] == 1:
            heading = BODY.search(text)
            if heading:
                start = heading.end()
        references = REFERENCES.search(text, start)
        end = references.start() if references else len(text)
        footer = FOOTER.search(text, start, end)
        if footer:
            end = footer.start()
        # Split on delimiters using positions in the original page string.
        boundaries = [(m.start(), m.end()) for m in BOUNDARY.finditer(text, start, end)]
        for stop, resume in [*boundaries, (end, end)]:
            raw = text[start:stop]
            sentence = raw.strip()
            left = start + len(raw) - len(raw.lstrip())
            caption = re.match(r"(?i)^(?:fig(?:ure)?\.?|table)\s+\d+", sentence)
            if not caption and len(sentence.split()) >= 4 and len(sentence) <= 1200:
                yield Excerpt(page["page_number"], left, left + len(sentence), sentence)
            start = resume
        if references:
            break


def _cosine(unit_a, unit_b):
    return sum(value * unit_b.get(term, 0.0) for term, value in unit_a.items())


def summarize(report):
    """Rank representative sentences by centroid similarity and redundancy."""
    candidates = []
    counts = []
    seen = set()
    for sentence in _sentences(report["pages"]):
        words = tuple(tokens(sentence.text))
        if words in seen:
            continue
        terms = Counter(word for word in words if word not in STOP)
        if terms:
            seen.add(words)
            candidates.append(sentence)
            counts.append(terms)
    n = len(counts)
    frequency = Counter(term for sentence in counts for term in sentence)
    idf = {term: 1 + math.log((1 + n) / (1 + df)) for term, df in frequency.items()}
    vectors = []
    centroid = Counter()
    for sentence in counts:
        vector = {term: (1 + math.log(tf)) * idf[term] for term, tf in sentence.items()}
        norm = math.sqrt(sum(value * value for value in vector.values()))
        unit = {term: value / norm for term, value in vector.items()}
        vectors.append(unit)
        centroid.update(unit)
    norm = math.sqrt(sum(value * value for value in centroid.values())) or 1.0
    centrality = [_cosine(v, centroid) / norm for v in vectors]
    selected = []
    remaining = list(range(n))
    redundancy = [0.0] * n
    while remaining and len(selected) < 3:
        best = max(remaining, key=lambda i: 0.7 * centrality[i] - 0.3 * redundancy[i])
        selected.append(best)
        remaining.remove(best)
        for i in remaining:
            redundancy[i] = max(redundancy[i], _cosine(vectors[i], vectors[best]))
        remaining = [i for i in remaining if redundancy[i] < 0.85]
    return {
        "document_id": report["document_id"],
        "source_filename": report["source_filename"],
        "excerpts": [asdict(candidates[i]) for i in sorted(selected)],
        "warnings": report["warnings"],
    }
