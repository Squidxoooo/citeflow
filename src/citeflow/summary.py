"""Extract a representative lead and a section-aware research brief."""

import math
import re
from collections import Counter
from dataclasses import asdict

from citeflow.brief import PROMPTS, glossary, guide
from citeflow.outline import MIN_PAGES, complete, long_guide
from citeflow.paper_text import AIM, DEPENDENT, SCOPE, STOP, line, readable, sentences
from citeflow.retrieval import tokens

INTRODUCTION = re.compile(
    r"(?i)\b(?:we (?:present|introduce|propose|investigate|develop|study)|"
    r"(?:paper|article|study|report|project) (?:presents|explores|examines|describes|proposes)|"
    r"aims to|designed to|is an? |can |helps |enables |allows |uses |used (?:for|to))"
)


def _priority(text, position):
    # Prefer a short, self-contained description of the subject over boilerplate.
    score = 0.18 / (1 + position) + 0.25 * bool(INTRODUCTION.search(text))
    if re.match(r"(?i)^(?:it|they|these|this (?:is|was|allows|helps)|for example)\b", text):
        score -= 0.15
    if re.match(r"^(?:Performs|Provides|Proposes|Describes|Uses|Shows) ", text):
        score -= 0.15
    if re.match(r"^[A-Z0-9-]+: [A-Z]", text):
        score -= 0.45
    if re.match(r"^(While |Although |Despite |However, |Additionally, )", text):
        score -= 0.2
    if re.search(r"\b(?:is an?|introduces?|presents?|we (?:propose|present|study))\b", text, re.I):
        score += 0.2
    if len(text) > 180:
        score -= 0.12
    if not text.endswith((".", "!", "?", "”")) or len(text) > 225:
        score -= 0.25
    if re.search(r"(?i)\b(?:archived|cited as|github|for details|acknowledge)\b", text):
        score -= 0.35
    if SCOPE.search(text):
        score += 1.25
    if AIM.search(text):
        score += 0.75
    if DEPENDENT.search(text):
        score -= 1.2
    return score


def _cosine(unit_a, unit_b):
    return sum(value * unit_b.get(term, 0.0) for term, value in unit_a.items())


def summarize(report):
    """Rank representative sentences by centroid similarity and redundancy."""
    long = len(report["pages"]) >= MIN_PAGES
    candidates = []
    counts = []
    display_texts = []
    seen = set()
    for sentence in sentences(report["pages"]):
        display = readable(sentence.text)
        if (
            (long and not complete(display))
            or display.isupper()
            or len(display) > 310
            or not 3 <= len(display.split()) <= 44
            or display.count("(") != display.count(")")
            or re.search(r"(?i)\b(?:at|in|see|of|from|to|by)\.$", display)
            or re.search(
                r"(?i)\b(?:extend thanks|we thank|acknowledgments|funding work)\b", display
            )
        ):
            continue
        words = tuple(tokens(display))
        if words in seen:
            continue
        terms = Counter(word for word in words if word not in STOP)
        if terms:
            seen.add(words)
            candidates.append(sentence)
            display_texts.append(display)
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
    priority = [_priority(t, i) for i, t in enumerate(display_texts)]
    if long:
        title_terms = set(tokens(report.get("metadata", {}).get("title") or "")) - STOP
        first = candidates[0].page_number if candidates else 1
        for i, sentence in enumerate(candidates):
            # Let reports with cover sheets lead with the question on the
            # first page of prose. A later example rarely describes the work.
            priority[i] += 0.19 * min(3, len(title_terms.intersection(counts[i])))
            priority[i] += (
                0.85
                if sentence.page_number == first
                else (-0.75 if sentence.page_number > first + 2 else 0)
            )
            if sentence.page_number == 1:
                priority[i] += 0.8
                if re.match(
                    r"^(?:The authors (?:train|show|propose)|"
                    r"This (?:report|paper) (?:presents|introduces))",
                    display_texts[i],
                ):
                    priority[i] += 0.7
    remaining = list(range(n))
    redundancy = [0.0] * n
    # Keep the legacy points field compact for existing API consumers.
    budget = 82
    while remaining and len(selected) < 4:
        best = max(
            remaining,
            key=lambda i: (
                0.7 * centrality[i] - 0.45 * redundancy[i] + priority[i] * (0.45 if selected else 1)
            ),
        )
        budget -= len(display_texts[best].split())
        selected.append(best)
        remaining.remove(best)
        if len(selected) == 1:
            # Keep details tied to the subject named in the lead.
            subjects = set(re.findall(r"\b[A-Z][a-z]*[A-Z][\w-]*\b", display_texts[best]))
            for i in remaining:
                if subjects.intersection(display_texts[i].split()):
                    priority[i] += 0.32
        for i in remaining:
            redundancy[i] = max(redundancy[i], _cosine(vectors[i], vectors[best]))
        remaining = [
            i
            for i in remaining
            if redundancy[i] < 0.72
            and len(display_texts[i].split()) <= min(budget, 34)
            and priority[i] > -0.3
            and display_texts[i].endswith((".", "!", "?", "”"))
        ]

    points = [line(candidates[i]) for i in sorted(selected[1:])]
    lead = line(candidates[selected[0]]) if selected else None
    main, outline = long_guide(report["pages"]) if long else (None, [])
    sections = guide(report, lead, candidates=main)
    return {
        "document_id": report["document_id"],
        "metadata": report.get("metadata", {}),
        "source_filename": report["source_filename"],
        "excerpts": [asdict(candidates[i]) for i in sorted(selected[:3])],
        "overview": lead,
        "sections": sections,
        "outline": outline,
        "terms": glossary(sections, report.get("metadata", {}).get("title", "")),
        "prompts": [PROMPTS[x["kind"]] for x in sections if x["kind"] in PROMPTS],
        "points": points,
        "warnings": report["warnings"],
    }
