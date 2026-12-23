"""Short, single-document answers. No conversation or upload is stored here."""

import math
import re
from collections import Counter

import numpy as np

from citeflow.answer import locate
from citeflow.brief import CUES
from citeflow.paper_text import STOP, line, readable, sentences
from citeflow.retrieval import tokens
from citeflow.summary import summarize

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
    r"what (?:problem|question) (?:does|did) (?:this|it|this paper|the paper) "
    r"(?:address|tackle|solve|answer)|what(?: s| is) the point|tldr|tl dr|eli5)"
)
MORE = {"tell me more", "more", "go on", "elaborate", "explain further", "what else"}
IGNORED = STOP | set(
    "what why when where which who how does do did would should could you me about "
    "paper pdf document explain tell say says find there any".split()
)


def normalize(question: str):
    text = " ".join(tokens(question))
    text = re.sub(r"^(?:please |can you |could you )+", "", text)
    return re.sub(
        r" (?:please|in (?:simple|plain|simpler) (?:terms|language|english|words)|"
        r"like i(?: m| am)? [0-9]+|for (?:me|a beginner))$",
        "",
        text,
    )


# Only whole, generic prompts can skip semantic search. A specific question like
# "What were the findings about children?" must retain its subject.
SECTION_QUESTIONS = {
    "method": (
        r"how (?:does|did) (?:it|this|the (?:method|approach|model|algorithm|tool)) work|"
        r"how (?:did (?:they|the authors) do (?:it|this)|was (?:this|the study) done)|"
        r"(?:what|which) (?:method|methods|approach) (?:did they use|was used|were used)"
    ),
    "results": (
        r"what (?:was|is|were|are|s) (?:the )?(?:main |key |biggest )?"
        r"(?:findings?|results?|outcomes?|takeaways?)|"
        r"what did (?:they|the authors|the study) find"
    ),
    "limits": (
        r"(?:what (?:are|were) (?:the |its |this study s )?|any |are there any )?"
        r"(?:limitations|weaknesses|caveats|limitations of (?:this|the) study)"
    ),
    "use": r"what (?:could|can) i use (?:it|this) for|what can (?:it|this) do",
    "discussion": r"why (?:do these findings|does (?:that|this|it)) matter",
}


# A matching topic alone cannot establish performance. Require the right kind
# of evidence and a literal subject match when the reader supplies a name.
METRIC = (
    r"how many (?:questions |items |cases )?did (.+?) (?:get right|answer correctly)|"
    r"how (?:well|accurately) did (.+?) (?:perform|do)|"
    r"what (?:is|was) (.+?) s (?:score|accuracy)|"
    r"what (?:is|was) the (?:accuracy|score) of (.+?)|"
    r"how accurate (?:is|was) (.+)"
)
DESIGN = (
    r"how did (?:they|the authors|the researchers) (?:test|evaluate|assess|train) (.+)|"
    r"how (?:is|was) (.+) (?:tested|evaluated|assessed|trained)|how does (.+) work"
)


def targeted_answer(report, prompt):
    metric = re.fullmatch(METRIC, prompt)
    match = metric or re.fullmatch(DESIGN, prompt)
    if not match:
        return None
    subject = next(value for value in match.groups() if value)
    generic = subject in {"it", "this", "the model", "the tool", "the system"}
    brief = summarize(report)
    lead = brief["overview"]
    if lead and not metric and prompt.endswith(" work"):
        core = lead["text"]
        if subject.removeprefix("the ") in tokens(core) and re.search(
            r"(?i)based (?:solely )?on|relies on|uses ", core
        ):
            return [lead]
    for section in brief["sections"]:
        if section["kind"] != ("results" if metric else "method"):
            continue
        for item in section["lines"]:
            text = item["text"]
            if metric and not re.search(
                r"\b(?:correct|accuracy|accurate|scored?|success rate|answered correctly)\b",
                text,
                re.I,
            ):
                continue
            if re.search(r"\btrain(?:ed)?\b", prompt) and not re.search(
                r"\btrain(?:ed|ing)?\b", text, re.I
            ):
                continue
            context = text
            if not metric and brief["overview"] and re.match(r"^It ", text):
                context = brief["overview"]["text"]
            if generic or re.search(rf"\b{re.escape(subject)}\b", " ".join(tokens(context))):
                return [item]
    return [] if metric else None


def section_answer(report, prompt):
    target = next(
        (key for key, pattern in SECTION_QUESTIONS.items() if re.fullmatch(pattern, prompt)),
        None,
    )
    if not target:
        return None
    brief = summarize(report)
    for section in brief["sections"]:
        if section["kind"] == target:
            return section["lines"]
    # A one-sentence result may already have been chosen as the lead.
    lead = brief["overview"]
    if lead and re.search(CUES[target], lead["text"], re.I):
        return [lead]
    # Short abstracts sometimes report a score in the present tense without
    # a Results heading. Use an explicit measured result from the same paper.
    if target == "results":
        for item in brief["points"]:
            if re.search(
                r"\b(?:achieves?|scores?|outperforms?)\b[^.]{0,70}\d",
                item["text"],
                re.I,
            ):
                return [item]
    return []


def overview_reply(report, question, previous):
    """Return None for topical questions so they go through semantic retrieval."""
    prompt = normalize(question)
    section = section_answer(report, prompt)
    if section is not None:
        return section
    targeted = targeted_answer(report, prompt)
    if targeted is not None:
        return targeted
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
    for section in brief["sections"]:
        if section["kind"] == "results":
            return [brief["overview"], section["lines"][0]]
    return [brief["overview"], *brief["points"][:1]]


def score_table(pages, question):
    """Return a page to inspect when extraction has lost the model/score columns.

    Require a benchmark label and the requested names in the same local table.
    Never pair values with models by counting cells in flattened text.
    """
    prompt = normalize(question)
    if not re.search(r"\b\d+ shot\b|(?:different|two|both|multiple) .*scores?\b", prompt):
        return None
    names = set(re.findall(r"\b[A-Z][A-Za-z0-9-]+\b", question)) - {
        "What",
        "Did",
        "How",
        "Which",
        "Why",
        "Was",
        "Is",
        "Does",
        "Compare",
        "When",
    }
    labels = {n for n in names if n.isupper() and len(n) >= 3}
    if not labels:
        return None
    settings = set(re.findall(r"\b\d+ shot\b", prompt))
    for page in pages:
        text = page["text"]
        for label in sorted(labels):
            for m in re.finditer(rf"(?m)^{re.escape(label)}[ \t]*$", text):
                header = text[max(0, m.start() - 250) : m.end()]
                if not all(n in header for n in names):
                    continue
                row = text[m.end() : m.end() + 460]
                if len(re.findall(r"(?m)^\d+(?:\.\d+)?%", row)) < 3:
                    continue
                if all(s in normalize(row) for s in settings):
                    return page["page_number"]
    return None


def supports_question(question, evidence):
    """Require evidence for the requested property, beyond a shared product name."""
    prompt = normalize(question)
    words = set(tokens(evidence))
    if re.match(r"^(?:can|could|do|does|did|is|are|was|were|will|has|have)\b", prompt):
        terms = (
            set(prompt.split())
            - IGNORED
            - {"can", "use", "used", "work", "works", "support", "supports", "able", "allow"}
        )
        # A partial hit on the tool name must not validate an unseen use case.
        if len(terms) >= 2 and len(terms & words) < max(2, math.ceil(len(terms) * 0.6)):
            return False
    if re.search(r"\b(?:faster|slower|speed|runtime|latency|speedup)\b", prompt):
        if not re.search(
            r"\b(?:fast\w*|slow\w*|speed\w*|runtime|latency|seconds?|time)\b", evidence, re.I
        ):
            return False
    if re.search(r"\b\d+ shot\b|different .*scores?\b", prompt):
        if any(s not in normalize(evidence) for s in re.findall(r"\b\d+ shot\b", prompt)):
            return False
        if re.search(r"different .*scores?\b", prompt) and evidence.count("%") < 2:
            return False
        if any(
            w.lower() not in words
            for name in re.findall(r"\b[A-Z][\w-]*\b", question)[1:]
            for w in tokens(name)
        ):
            return False
        if len(re.findall(r"\d+\.\d+", evidence)) >= 5:
            return False
    return True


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
    hits = index.search(query, "hybrid", 6)
    # Specific lists often sit outside the passages dominated by a repeated paper title.
    listing = re.search(
        r"\b(?:sizes|variants|versions|types|kinds|categories|stages|steps)\b", prompt
    )
    # Select complete sentences intersecting a top passage, even at a window boundary.
    ranges = [h.passage for h in hits]
    candidates = [
        s
        for s in sentences(pages, include_appendix=True)
        if len(s.text) <= 600
        and not s.text.isupper()
        and (
            listing
            and listing[0] in s.text.lower()
            and ":" in s.text
            or any(
                s.page_number == p.page_number
                and s.char_start < p.char_end
                and s.char_end > p.char_start
                for p in ranges
            )
        )
        and supports_question(topic, s.text)
    ][:50]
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
        if listing and listing[0] in row and ":" in texts[i]:
            score += 0.7
        if not texts[i][:1].isupper() or not texts[i].endswith((".", "!", "?")):
            score -= 0.15
        if re.search(
            r"(?i)\b(?:see|shown in) (?:figure|table)|\bcontribut(?:ed|ions)|\bwe thank", texts[i]
        ):
            score -= 0.45
        # Preserve semantic matches with no shared words. A rare exact phrase can
        # also distinguish evidence whose subject was named in the previous sentence.
        if (similarity[i] >= 0.29 and score >= 0.37) or (phrase and overlap >= 0.5):
            ranked.append((score, candidates[i]))
    ranked.sort(key=lambda pair: -pair[0])
    return [s for _, s in ranked[1 if more else 0 :]]


def answer_document(index, reader, pages, question, previous=""):
    """Keep evidence intact when a generated short answer cannot be verified."""
    prompt = normalize(question)
    # A named class often follows its purpose in a separate sentence. Demand
    # both the requested function and an explicit implementation relation.
    target = re.fullmatch(
        r"(?:which|what) (?:class|data structure|module|function) implements (.+)", prompt
    )
    if target:
        terms = set(tokens(target[1])) - IGNORED - {"s", "feature", "functionality", "function"}
        for sentence in sentences(pages, include_appendix=True):
            if not re.search(
                r"\b(?:is|was) implemented (?:in|by|using) (?:the )?[\w.-]+ "
                r"(?:class|function|module)\b",
                readable(sentence.text),
            ):
                continue
            page = pages[sentence.page_number - 1]["text"]
            context = page[max(0, sentence.char_start - 300) : sentence.char_end]
            # Exclude names already in the paper's title when checking context.
            heading = set(tokens(pages[0]["text"].split("\n", 1)[0]))
            topic = terms - heading
            if topic and topic.issubset(tokens(context)):
                return [line(sentence)]
    candidates = _rank(index, pages, question, previous)
    if re.search(r"\b(?:differ|compare|difference|unlike)\b|different (?:from|than|to)", prompt):
        candidates = [
            c
            for c in candidates
            if re.search(
                r"\b(?:unlike|compared|than|different|whereas|contrast|versus|vs)\b", c.text, re.I
            )
        ]
    if re.search(r"\bhow (?:much|many)\b", prompt):
        candidates = [
            c for c in candidates if re.search(r"\d|\b(?:one|two|three|four|five)\b", c.text, re.I)
        ]
    years = set(re.findall(r"\b(?:19|20)\d{2}\b", prompt))
    if years:
        candidates = [c for c in candidates if years.issubset(tokens(c.text))]
    if not candidates:
        return []
    result = line(candidates[0])
    text = result["text"]
    # A topic match alone does not establish a number, attribution or price.
    for intent, evidence in (
        (r"\bpass rate\b", r"pass|success rate"),
        (r"how (?:many|much)|what year|when (?:did|was)", r"\d|\b(?:one|two|three|four|five)\b"),
        (r"\b(?:price|costs?|pricing|revenue|budget)\b", r"[$€£₹]|price|cost|revenue|budget"),
        (r"\b(?:invented|created|wrote|authored|founded)\b", r"invent|creat|wrote|author|found"),
    ):
        if re.search(intent, question, re.I) and not re.search(evidence, text, re.I):
            return []
    # Only emphasize a short phrase present in the linked text.
    prediction = reader.generate(question, text)
    match = locate(text, prediction)
    if (
        match
        and len(match.group()) >= 2
        and len(match.group().split()) <= 10
        and set(tokens(prediction)) - set(tokens(question)) - IGNORED
    ):
        phrase = match.group()
        # Put short supported identifiers first. Never promote a negated or hedged match.
        if (
            re.fullmatch(r"[A-Z][A-Z0-9-]{1,24}", phrase)
            and prompt.startswith(("which ", "what "))
            and not re.search(r"\b(?:no|not|never|without|might|may|could|unlike)\b", text, re.I)
        ):
            result["text"] = phrase + "."
        result["focus"] = phrase
    return [result]
