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
REFERENCES = re.compile(
    r"(?im)^\s*(?:\d+[.\s]+)?(?:references|bibliography|acknowledg[e]?ments|funding)\s*$"
)
BOUNDARY = re.compile(
    r'(?<!\b[A-Z]\.)(?<=[.!?])\s+(?=[A-Za-z“"(])|\n[ \t]*\n|•\s*|\n-\s*\n?'
    r"|(?:^|(?<=\n)|(?<=[.?!])\s+|(?<=[A-Z]{2})[ \t]+)\d{1,2}[.)]\s+(?=[A-Z])"
)
FOOTER = re.compile(r"(?im)^.{0,100}\(\d{4}\)\. [^\n]*Journal of Open Source Software")


@dataclass(frozen=True)
class Excerpt:
    page_number: int
    char_start: int
    char_end: int
    text: str


# Clean display text separately. The source text and offsets always refer to the PDF.
CITATION = re.compile(
    r"\s*\[\d[\d ,–-]*\](?=\s|[.,]|$)|"
    r"\s*\([A-Z][^()\d]{1,70}\b(?:19|20)\d{2}[a-z]?\)"
)
HEADING = re.compile(
    r"(?i)^(?:abstract|summary|introduction|executive summary|overview|"
    r"key (?:findings|features)|background|conclusion[s]?)\s*[:.\n]\s*"
)
PAGE_HEADER = re.compile(r"(?i)\A[^.!?\n]{0,110}?\bpage\s+\d+(?:\s+of\s+\d+)?\b[ \t]*")
NOISE = re.compile(
    r"(?i)^(?:fig(?:ure)?\.?|table|section|chapter)\s+\d+|"
    r"\b(?:doi:|https?://|copyright|all rights reserved|creative commons|"
    r"submitted:|journal of open source software|arxiv:)"
)
INTRODUCTION = re.compile(
    r"(?i)\b(?:we (?:present|introduce|propose|investigate|develop|study)|"
    r"(?:paper|article|study|report|project) (?:presents|explores|examines|describes|proposes)|"
    r"aims to|designed to|is an? |can |helps |enables |allows |uses |used (?:for|to))"
)
TABLE_ROW = re.compile(
    r"^([A-Z][\w&+/-]*(?: (?:[A-Z][\w&+/-]*|&)){0,5}) "
    r"(Matches|Shows|Summari[sz]es|Lets|Uses|Provides|Allows|Helps|Tracks|Keeps|"
    r"Displays|Enables|Finds|Records|Sends|Supports|Creates|Checks|Stores)\b"
)


def readable(text: str) -> str:
    """Rejoin wrapped words and remove common inline reference markers."""
    text = re.sub(r"(?<=\w)-\s*\n\s*(?=[a-z])", "", text)
    text = " ".join(text.split())
    text = CITATION.sub("", text)
    text = re.sub(r",\s*(?=[,.])", "", text)
    text = re.sub(r"^(?:For these reasons|In this (?:paper|study)),? we ", "We ", text)
    text = re.sub(r"^Finally,? (\w)", lambda m: m[1].upper(), text)
    text = re.sub(r"^This allows ([A-Z][\w-]+) to ", r"\1 can ", text)

    def as_sentence(row):
        label, verb = row.groups()
        # Extracted two-column tables often concatenate a label with its description.
        # Preserve the full label in the linked evidence, even for redundant headings.
        if label.endswith("ing") and verb.lower().startswith(label.split()[-1][:-3].lower()):
            return f"It {verb.lower()}"
        if label.endswith(("s", "ing")) or " & " in label:
            label += " feature"
        return f"The {label} {verb.lower()}"

    return TABLE_ROW.sub(as_sentence, text)


def sentences(pages):
    margins = Counter(
        line.strip()
        for p in pages
        for line in p["text"].strip().splitlines()[:1]
        if 3 < len(line.strip()) < 110 and not line.endswith((".", "!", "?"))
    )
    for page in pages:
        text = page["text"]
        start = 0
        if page["page_number"] == 1:
            heading = BODY.search(text)
            if heading:
                start = heading.end()
        if not start:
            header = PAGE_HEADER.match(text)
            if header:
                start = header.end()
            elif margins[text.partition("\n")[0].strip()] > 1:
                start = len(text.partition("\n")[0])
        references = REFERENCES.search(text, start)
        end = references.start() if references else len(text)
        footer = FOOTER.search(text, start, end)
        if footer:
            end = footer.start()
        for stop, resume in [
            *((m.start(), m.end()) for m in BOUNDARY.finditer(text, start, end)),
            (end, end),
        ]:
            raw = text[start:stop]
            sentence = HEADING.sub("", raw.strip()).strip()
            left = start + len(raw.rstrip()) - len(sentence)
            if 3 <= len(sentence.split()) and len(sentence) <= 1200 and not NOISE.search(sentence):
                yield Excerpt(page["page_number"], left, left + len(sentence), sentence)
            start = resume
        if references:
            break


def line(excerpt):
    return {"text": readable(excerpt.text), "source": asdict(excerpt)}


def _priority(text, position):
    # Prefer a short, self-contained description of the subject over boilerplate.
    score = 0.18 / (1 + position) + 0.25 * bool(INTRODUCTION.search(text))
    if re.match(r"(?i)^(?:it|they|these|this (?:is|was|allows|helps)|for example)\b", text):
        score -= 0.15
    if re.match(r"^(?:Performs|Provides|Proposes|Describes|Uses|Shows) ", text):
        score -= 0.15
    if re.match(r"^[A-Z0-9-]+: [A-Z]", text):
        score -= 0.45
    if len(text) > 180:
        score -= 0.12
    if not text.endswith((".", "!", "?", "”")) or len(text) > 225:
        score -= 0.25
    if re.search(r"(?i)\b(?:archived|cited as|github|for details|acknowledge)\b", text):
        score -= 0.35
    return score


def _cosine(unit_a, unit_b):
    return sum(value * unit_b.get(term, 0.0) for term, value in unit_a.items())


def summarize(report):
    """Rank representative sentences by centroid similarity and redundancy."""
    candidates = []
    counts = []
    display_texts = []
    seen = set()
    for sentence in sentences(report["pages"]):
        display = readable(sentence.text)
        if (
            display.isupper()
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
    remaining = list(range(n))
    redundancy = [0.0] * n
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
    return {
        "document_id": report["document_id"],
        "source_filename": report["source_filename"],
        "excerpts": [asdict(candidates[i]) for i in sorted(selected[:3])],
        "overview": line(candidates[selected[0]]) if selected else None,
        "points": points,
        "warnings": report["warnings"],
    }
