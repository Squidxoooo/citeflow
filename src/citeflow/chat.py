"""Short, single-document answers. No conversation or upload is stored here."""

import math
import re
from collections import Counter

import numpy as np

from citeflow.answer import locate
from citeflow.retrieval import tokens
from citeflow.summary import STOP, line, readable, sentences, summarize

DOCUMENT = r"(?:(?:this|the|my|your) )?(?:pdf|paper|document|article|report|file|study)|this|it"
TOPIC = (
    r"(?:main (?:idea|point|purpose|topic)|key (?:points|features|takeaways)|summary|overview|gist)"
)
OVERVIEW = re.compile(
    rf"(?:what (?:is|s) (?:{DOCUMENT})(?: (?:all )?about| explaining| saying| trying to say)?|"
    rf"what (?:does|is) (?:{DOCUMENT}) (?:explain|discuss|cover|describe|say|talk about)|"
    rf"(?:explain|summari[sz]e|describe|sum up|tell me about)(?: (?:{DOCUMENT}))?|"
    rf"(?:what (?:is|s|are) |give me |show me |tell me |list )?"
    rf"(?:(?:the|a) )?(?:brief |short )?{TOPIC}(?: (?:of|in|from) (?:{DOCUMENT}))?|"
    r"tldr|tl dr)"
)
MORE = {"tell me more", "more", "go on", "elaborate", "explain further", "what else"}
IGNORED = STOP | set(
    "what why when where which who how does do did would should could you me about "
    "paper pdf document explain tell say says find there any".split()
)


def normalize(question: str):
    text = " ".join(tokens(question))
    text = re.sub(r"^(?:please |can you |could you )+", "", text)
    return re.sub(r" (?:please|in (?:simple|plain) (?:terms|language|english|words))$", "", text)


def overview_reply(report, question, previous):
    """Return None for topical questions so they go through semantic retrieval."""
    prompt = normalize(question)
    follow = prompt in MORE and OVERVIEW.fullmatch(normalize(previous))
    if not follow and not OVERVIEW.fullmatch(prompt):
        return None
    brief = summarize(report)
    if not brief["overview"]:
        return []
    if follow and "key " in normalize(previous):
        return [brief["overview"]]
    if follow:
        return brief["points"][1:]
    if "key " in prompt and brief["points"]:
        return brief["points"]
    return [brief["overview"], *brief["points"][:1]]


def _rank(index, pages, question, previous):
    prompt = normalize(question)
    more = prompt in MORE
    if more and not previous:
        return []
    topic = previous if more else question
    follow = (
        previous
        and not OVERVIEW.fullmatch(normalize(previous))
        and re.search(r"\b(?:it|that|those|they|its|them|their|this)\b", prompt)
    )
    # Be conservative about named identifiers that the document never mentions.
    identifiers = re.findall(r"\b[A-Z]{2,}[0-9]*\b", topic)
    if not topic.isupper() and any(
        word.lower() not in IGNORED and word.lower() not in index.postings for word in identifiers
    ):
        return []
    query = f"{topic} {previous}" if follow and not more else topic
    hits = index.search(query, "hybrid", 5)
    # Select complete sentences intersecting a top passage, even at a window boundary.
    ranges = [h.passage for h in hits]
    candidates = [
        s
        for s in sentences(pages)
        if len(s.text) <= 540
        and not s.text.isupper()
        and any(
            s.page_number == p.page_number
            and s.char_start < p.char_end
            and s.char_end > p.char_start
            for p in ranges
        )
    ]
    if not candidates:
        return []
    texts = [readable(s.text) for s in candidates]
    vectors = index.encoder.encode([topic, query, *texts])
    vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
    similarity = vectors[2:] @ vectors[0]
    contextual = vectors[2:] @ vectors[1]
    # A repeated paper title can drown out rare, informative words. Give more
    # weight to terms that occur in fewer candidate sentences and to adjacent pairs.
    terms = [word for word in tokens(topic) if word not in IGNORED]
    words = [[w for w in tokens(t) if w not in IGNORED] for t in texts]
    frequency = Counter(word for row in words for word in set(row))
    weights = {w: math.log((1 + len(texts)) / frequency[w]) for w in terms if frequency[w]}
    pairs = set(zip(terms, terms[1:]))
    ranked = []
    for i, row in enumerate(words):
        shared = weights.keys() & set(row)
        overlap = sum(weights[w] for w in sorted(shared)) / (sum(weights.values()) or 1)
        phrase = bool(pairs.intersection(zip(row, row[1:])))
        meaning = 0.8 * similarity[i] + 0.2 * contextual[i]
        score = meaning + 0.65 * overlap + 0.2 * phrase
        # Preserve semantic matches with no shared words. A rare exact phrase can
        # also distinguish evidence whose subject was named in the previous sentence.
        if (similarity[i] >= 0.29 and score >= 0.37) or (phrase and overlap >= 0.5):
            ranked.append((score, candidates[i]))
    ranked.sort(key=lambda pair: -pair[0])
    return [s for _, s in ranked[1 if more else 0 :]]


def answer_document(index, reader, pages, question, previous=""):
    """Keep evidence intact when a generated short answer cannot be verified."""
    candidates = _rank(index, pages, question, previous)
    if not candidates:
        return []
    result = line(candidates[0])
    text = result["text"]
    # A topic match alone does not establish a number, attribution or price.
    for intent, evidence in (
        (r"how (?:many|much)|what year|when (?:did|was)", r"\d|\b(?:one|two|three|four|five)\b"),
        (r"\b(?:price|costs?|pricing|revenue|budget)\b", r"[$€£₹]|price|cost|revenue|budget"),
        (r"\b(?:invented|created|wrote|authored|founded)\b", r"invent|creat|wrote|author|found"),
    ):
        if re.search(intent, question, re.I) and not re.search(evidence, text, re.I):
            return []
    # The model can draw attention to a short phrase, never supply unsupported facts.
    prediction = reader.generate(question, text)
    match = locate(text, prediction)
    if (
        match
        and len(match.group()) >= 2
        and len(match.group().split()) <= 10
        and set(tokens(prediction)) - set(tokens(question)) - IGNORED
    ):
        result["focus"] = match.group()
    return [result]
