"""Short, single-document answers. No conversation or upload is stored here."""

import math
import re
from collections import Counter

import numpy as np

from citeflow.answer import locate
from citeflow.brief import CUES, reading_point
from citeflow.paper_text import AIM, SCOPE, STOP, line, readable, sentences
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
    r"what (?:should i (?:remember|take away) from|can i learn from) (?:this|the) (?:paper|study)|"
    r"what (?:problem|question) (?:are|were) (?:they|the authors|the researchers) "
    r"(?:trying|aiming) to (?:address|tackle|solve|answer)|"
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
    text = re.sub(
        r"^(?:hey |hi |hello |so |ok |okay |please |can you |could you |would you )+", "", text
    )
    return re.sub(
        r"(?: (?:please|to me|in (?:bullet points?|bullets|a nutshell)|"
        r"in (?:simple|plain|simpler) (?:terms|language|english|words)|"
        r"like i(?: m| am)? [0-9]+|for (?:me|a beginner)))+$",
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
        r"what did (?:they|the authors|the study|the researchers) (?:actually )?"
        r"(?:find|discover|find out|conclude)|what (?:were|are) the (?:main |key )?"
        r"(?:findings|results) of (?:this|the) (?:paper|study)"
    ),
    "limits": (
        r"(?:what (?:are|were) (?:the |its |this study s )?|any |are there any )?"
        r"(?:limitations|weaknesses|caveats|drawbacks)(?: of (?:this|the) (?:paper|study))?"
    ),
    "use": r"what (?:could|can) (?:i|we) use (?:it|this) for|what can (?:it|this) do|"
    r"how (?:can|could) (?:i|we) use (?:this|it)|what are the (?:practical )?applications",
    "discussion": r"why (?:do these findings|does (?:that|this|it)) matter|"
    r"why (?:is|was) (?:this|it|that|this study|this paper) important|so what",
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


_DISCOVERY = re.compile(
    r"^(?:this is|we report|the authors report|we present) the first (?:direct )?"
    r"(?:detection|observation|measurement|evidence|demonstration|discovery)\b",
    re.I,
)
_REPORTED = re.compile(
    r"^(?:we (?:also )?(?:see|find|found|show|observed|demonstrate) that|"
    r"(?:our|the) (?:experiments|results|observations|findings) (?:show|suggest|demonstrate)|"
    r"(?:our|the) [\w -]{1,55} (?:achieves?|outperforms?|was observed with))\b",
    re.I,
)
_BACKGROUND = re.compile(
    r"^(?:\(?\d{4}\)|a study of |previous |prior |to achieve |analysis of .+ has been |"
    r"[\w-]+ et al\.|[\w-]+ \(\d{4}\))|\b(?:prior studies|earlier research)\b",
    re.I,
)


def _contributions(brief, pages):
    """Anchor broad questions in the opening contribution and the authors' own results."""
    lead = brief["overview"]
    findings = next((s["lines"] for s in brief["sections"] if s["kind"] == "results"), [])
    findings = [item for item in findings if not _BACKGROUND.search(item["text"])]
    if not lead:
        return [], findings
    opening = []
    for s in sentences(pages[:2]):
        text = readable(s.text)
        if 35 <= len(text) <= 340 and text.endswith("."):
            opening.append((text, s))
        if len(opening) >= 12:
            break
    # Centrality can bury the abstract when it contains a long dataset description.
    # Also prefer a stated discovery over a detail like a detector's frequency.
    if not (AIM.search(lead["text"]) or SCOPE.search(lead["text"])) or (
        opening and lead["source"]["page_number"] > opening[0][1].page_number
    ):
        for text, s in opening:
            if (
                _DISCOVERY.search(text)
                or re.search(
                    r"^(?:we|the authors) (?:present|introduce|propose|report|investigate|"
                    r"quantify|examine|measure|study|develop)\b|"
                    r"^we .{1,85}by (?:quantifying|measuring)\b",
                    text,
                    re.I,
                )
            ) and not _BACKGROUND.search(text):
                lead = line(s)
                lead["text"] = re.sub(
                    r"^We bring this issue to the attention of [^,]{1,60} by quantifying ",
                    "The researchers measure ",
                    text,
                )
                break
    if not findings:
        # Don't infer results from a heading or a mention of another study.
        for s in sentences(pages):
            text = readable(s.text)
            if (
                35 <= len(text) <= 320
                and text.endswith(".")
                and (_DISCOVERY.search(text) or _REPORTED.search(text))
            ):
                findings.append(line(s))
                if len(findings) == 2:
                    break
    findings.sort(key=lambda item: not bool(_DISCOVERY.search(item["text"])))
    return [lead], findings


TEST_DESIGN = re.compile(
    r"how (?:did (?:the authors|the researchers|they) (?:test|evaluate|validate) "
    r"(?:it|this|(?:the|their) (?:idea|method|approach|model|hypothesis))|"
    r"(?:was|were) (?:this|it|the model|the results) (?:tested|evaluated|validated))"
)


def _evaluation_design(pages):
    """Prefer what the authors actually evaluated to general discussion of a method."""
    evidence = []
    for sentence in sentences(pages):
        text = readable(sentence.text)
        if not 35 <= len(text) <= 330 or not text.endswith("."):
            continue
        if not re.search(
            r"\b(?:we|the authors|the researchers) (?:also |further )?"
            r"(?:test(?:ed)?|evaluat(?:e|ed)|validat(?:e|ed)|compar(?:e|ed)|"
            r"(?:conduct|run|perform|performed|conducted) [^.]{0,40}experiments?|"
            r"(?:(?:measure|estimate)d?|verify|verified|(?:obtain|record|train)(?:ed)?)"
            r"\b.{0,150}"
            r"\b(?:using|against|with|to test|test sets?|sample))\b",
            text,
            re.I,
        ):
            continue
        if re.search(r"\b(?:future|plan to|appendix|et al\.|figure \d|table \d)", text, re.I):
            continue
        score = int(bool(re.search(r"\b(?:on|against|using|across|with)\b", text, re.I)))
        score += 2 * bool(
            re.search(
                r"\b(?:datasets?|tests?|benchmarks?|participants?|subjects?|trials?|tasks?|"
                r"experiments?|controls?|samples?|patients?)\b",
                text,
                re.I,
            )
        )
        if score:
            evidence.append((score, sentence))
    if not evidence:
        return []
    result = line(max(evidence, key=lambda pair: pair[0])[1])
    result["text"] = reading_point(result["text"].removeprefix("In this section, "))
    return [result]


def section_answer(report, prompt):
    if TEST_DESIGN.fullmatch(prompt):
        return _evaluation_design(report["pages"])
    target = next(
        (key for key, pattern in SECTION_QUESTIONS.items() if re.fullmatch(pattern, prompt)),
        None,
    )
    if not target:
        return None
    brief = summarize(report)
    if target == "results":
        _, findings = _contributions(brief, report["pages"])
        if findings:
            return findings
    for section in brief["sections"]:
        if section["kind"] == target and target != "results":
            # A limitation of earlier work is not automatically a limitation of this paper.
            if target == "limits":
                return [
                    item
                    for item in section["lines"]
                    if not re.search(
                        r"\b(?:previous|prior|past|earlier|standard|traditional|existing) "
                        r"(?:[\w-]+ ){0,2}(?:work|systems?|research|models?|methods?|studies|"
                        r"approaches|techniques)\b",
                        item["text"],
                        re.I,
                    )
                ]
            return section["lines"]
    # A one-sentence result may already have been chosen as the lead.
    lead = brief["overview"]
    if (
        lead
        and not _BACKGROUND.search(lead["text"])
        and re.search(CUES[target], lead["text"], re.I)
    ):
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
    intro, findings = _contributions(brief, report["pages"])
    details = [item for item in findings if item["source"] != intro[0]["source"]]
    if "takeaway" in prompt or "remember" in prompt or "take away" in prompt:
        return intro + (details or brief["points"])[:2]
    if "key " in prompt and brief["points"]:
        return brief["points"]
    return intro + (details or brief["points"])[:1]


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
            # A negative distinction can be phrased as "without distinguishing".
            # Preserve the full sentence, including that negation.
            if "distinguish" not in terms or "distinguishing" not in words:
                return False
            if not all(
                w in words or any(t.startswith(w[:6]) for t in words) for w in terms if len(w) >= 6
            ):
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


# Query constraints apply before ranking. Shared entity names can dominate
# similarity, even when the sentence measures an entirely different property.
QUANTITY = r"\b(?:\d[\d,.]*|one|two|three|four|five|six|seven|eight|nine|ten)\b"
NUMBER = re.compile(QUANTITY, re.I)
TIME = re.compile(
    rf"(?:{QUANTITY}|\ban?)"
    + r"[ -]?(?:milliseconds?|seconds?|minutes?|hours?|days?|weeks?|months?|years?|ms)\b",
    re.I,
)
MEASUREMENT = re.compile(
    r"\b(?:how (?:many|much|long|deep|far|large|old|fast)|accuracy|percentage|"
    r"score|ratio|coefficient|error rate|frame rate|frequency range|temperature|latency|duration|"
    r"electricity|power consumption|emissions|median|mean age)\b"
)
# Keep this vocabulary small. A term match is a ranking hint, never a factual answer.
ALIASES = {
    "corpus": "dataset",
    "corpora": "dataset",
    "datasets": "dataset",
    "train": "training",
    "trained": "training",
    "retraining": "retrain",
    "pretrained": "pretraining",
    "deeper": "deep",
    "depth": "deep",
    "deepest": "deep",
    "earlier": "previous",
    "recent": "previous",
    "detect": "detected",
    "detection": "detected",
    "observed": "detected",
    "measured": "measure",
    "sample": "measure",
    "sampled": "measure",
    "gathered": "collected",
    "recorded": "measure",
    "optimization": "optimize",
    "optimizing": "optimize",
    "estimated": "estimate",
    "estimates": "estimate",
    "orbiting": "orbit",
    "classifications": "classify",
    "classification": "classify",
    "classified": "classify",
    "annotations": "classify",
}
FILLER = IGNORED | set(
    "s an author authors researcher researchers they use used using get got give given "
    "report reported according there during could would achieve achieved much many".split()
)


def _terms(text):
    text = re.sub(r"(?<=\w)-[ \t]*\n\s*(?=[a-z])", "", text)
    words = tokens(re.sub(r"(?i)\b(pre|re)[ -]train", r"\1train", text))
    return [
        ALIASES.get(w, w.removesuffix("s") if len(w) > 4 and not w.endswith("ss") else w)
        for w in words
        if w not in FILLER
    ]


def _answer_shape(prompt):
    """Require evidence of a quantity or names when the question calls for them."""
    size = re.search(r"^(?:how (?:big|large)|what (?:was|is) the size)\b", prompt)
    performance = re.search(
        r"^(?:what (?:was|is) .*performance|how (?:well|much better) did .+ perform)\b",
        prompt,
    )
    items = re.match(
        r"^(?:which|what) (?:\w+ ){0,3}?"
        r"(?:baselines|classifiers|corpora|datasets|models|metrics|modalities)\b",
        prompt,
    )
    if not (size or performance or items):
        return None

    def matches(text):
        if size:
            # A performance percentage or a publication date is not a size.
            return bool(
                re.search(
                    rf"{QUANTITY} +(?:[a-z-]+ +)?(?:samples?|observations?|items?|images?|"
                    r"documents?|texts?|records?|recordings?|instances?|examples?|words?|tokens?|rows?|"
                    r"posts?|sentences?|hours?|users?|participants?|questions?|[kmg]?b)\b"
                    rf"|\b(?:size|length) (?:of|is|was) {QUANTITY}",
                    text,
                    re.I,
                )
            )
        if performance:
            return bool(NUMBER.search(text))
        # A sentence promising a comparison or counting models does not name
        # them. Look for specific identifiers, a list, or explicit examples.
        labels = re.findall(r"\b(?:[A-Z][\w-]*[A-Z][\w-]*|[A-Z][a-z]+[-\d][\w-]*)\b", text)
        identifiers = [w for w in labels if not re.fullmatch(r"[A-Z]+\d+", w)]
        return bool(
            identifiers
            or re.search(
                r"\b(?:including|such as|namely|called)\b|: .+[,/]|, .+, (?:and|or) "
                r"|→|\\rightarrow|\b[a-z]{2}->[a-z]{2}\b",
                text,
                re.I,
            )
        )

    return matches


def _constraints(prompt, question):
    # Exact versions, datasets and population qualifiers cannot be interchanged.
    # An adjacent mention may supply scope (e.g. a dataset heading).
    names = set()
    if not question.isupper():
        for m in re.finditer(r"\b[A-Z]\w+(?:-\d+\w*)?\b", question):
            w = m[0]
            if w.lower() not in FILLER and (m.start() or not w.istitle()):
                names.add(w.lower())
    duration = re.search(r"\bhow long\b|\b(?:duration|elapsed time|training time)\b", prompt)
    condition = re.match(r"when (?:is|are|can|should|does|do)\b", prompt)
    duration = duration or re.match(
        r"(?:what|how long) (?:is|was) (?:the )?(?:\w+ )?period of ", prompt
    )
    date = not condition and re.search(
        r"^(?:when|what years?|what date|in (?:which|what) years?)\b", prompt
    )
    # Keep the quantity the user specifies separate from the one they ask for.
    # A duration for a different dataset size cannot answer this question.
    given_sizes = re.findall(
        r"\b\d+(?:[.,]\d+)*\s+(?:thousand|million|billion|trillion)\b", question.lower()
    )
    numeric = MEASUREMENT.search(prompt) and not prompt.startswith(("why ", "how did ", "how do "))
    count = re.search(
        r"\bhow (?:many|much) ((?:\w+ ){0,3}?\w+)"
        r"(?= (?:did|of|do|does|are|is|has|were|was|can|will|in|for|on|to)|$)",
        prompt,
    )
    # "How many records survived the filter?" has no auxiliary verb.
    # Use the plural subject in that construction, not an unrelated number.
    if not count or re.search(r"\w+s (?:\w+ly )?\w+ed\b", count[1]):
        count = re.search(r"\bhow many ((?:\w+ ){0,2}?\w{2,}s)\b", prompt)
    unit = _terms(count[1]) if count else []
    # Require a number tied to the count noun. A numbered reference elsewhere
    # in the paragraph is not evidence of the requested quantity.
    counted = None
    if unit and "how many" in prompt and unit[-1] not in {"more", "time", "times"}:
        noun = re.escape(unit[-1])
        counted = re.compile(
            rf"{QUANTITY}(?:[ -]+[\w-]+){{0,3}}[ -]+{noun}s?\b"
            rf"|\b{noun}s? (?:is|was|were|of|=|totaled?|numbered) {QUANTITY}",
            re.I,
        )
    # Preserve modifiers too. "Medical images" and "images" are different test sets.
    scope = (
        re.search(r" (?:on|among|during|in|for) ([\w ]+)$", prompt)
        if numeric
        else re.search(r" during ([\w ]+)$", prompt)
    )
    qualifiers = set(_terms(scope[1])) - {"training", "test", "set", "task"} if scope else set()
    relation = re.search(r"\bbetween (.+?) and (.+)$", prompt)
    related = []
    if relation:
        related = [set(_terms(part)) for part in relation.groups()]
    if subject := re.search(r"\bclassify (\w+)", prompt):
        related.append(set(_terms(subject[1])))
    property_head = re.match(
        r"what (?:is |was |were )?(?:the )?(\w+(?: \w+)?) "
        r"(?:concentration|content|level|amount|density|temperature|rate|emissions)\b",
        prompt,
    )
    if property_head:
        qualifiers.update(_terms(property_head[1]))
    cause = re.match(r"what (?:caused|produced|generated|led to|gave rise to) ", prompt)
    property_match = re.search(
        r"\b(?:price|costs?|pricing|revenue|budget|temperature|latency|median|electricity|"
        r"emissions|accuracy|error rate|frequency|ratio|percentage|coefficient|memory|"
        r"water|energy consumption|power consumption)\b",
        prompt,
    )
    measure = property_match[0] if property_match else ""
    patterns = {
        "percentage": r"%|percent",
        "frequency": r"frequency|\bhz\b",
        "electricity": r"electric|\bk?wh\b",
        "accuracy": r"accura|correct",
        "price": r"price|cost|[$€£₹]",
        "cost": r"price|cost|[$€£₹]",
        "error rate": r"error",
        "ratio": r"ratio|\bper\b",
    }
    target = re.compile(patterns.get(measure, measure), re.I)

    def accepts(text, words, context):
        if qualifiers and not qualifiers.issubset(words):
            if not qualifiers.issubset(set(words).union(_terms(context))):
                return False
        if any(group and group.isdisjoint(words) for group in related):
            return False
        if cause and not re.search(
            r"\b(?:caus\w+|from|generat\w+|produc\w+|due to|led to|origin\w+|result\w*)\b",
            text,
            re.I,
        ):
            return False
        if any(size not in text.lower() for size in given_sizes):
            return False
        match = counted.search(text) if counted else None
        if counted and not match:
            return False
        if match and not re.search(r"\b(?:types?|kinds?|groups?|sets?) of\b", prompt):
            # A number of categories does not give the number of observations.
            if re.search(r"\b(?:types?|kinds?|groups?|sets?) of\b", match[0], re.I):
                return False
        if numeric and not NUMBER.search(text):
            return False
        if measure == "error rate" and not re.search(
            r"\b(?:\d+(?:\.\d+)?(?:\s?%| percent)|0\.\d+\b)", text
        ):
            return False
        if duration and not TIME.search(text):
            return False
        if date and not re.search(
            r"\b(?:19|20)\d{2}\b|\d+:\d+|\b(?:days?|years?) (?:after|before)", text
        ):
            return False
        if (
            unit
            and unit[-1] not in words
            and unit[-1] not in {"time", "money", "longer", "more", "less"}
        ):
            return False
        return not measure or target.search(text)

    return names, accepts


def _rank(index, pages, question, previous):
    prompt = normalize(question)
    more = prompt in MORE
    if more and not previous:
        return []
    topic = previous if more else question
    prompt = normalize(topic)
    follow = (
        previous
        and not more
        and not OVERVIEW.fullmatch(normalize(previous))
        and re.search(r"\b(?:it|that|those|they|its|them|their|this)\b", prompt)
    )
    query = f"{topic} {previous}" if follow else topic
    names, accepts = _constraints(prompt, topic)
    shape = _answer_shape(prompt)
    terms = _terms(prompt)
    # A method named in the title need not be repeated in every sentence.
    # Keep hard name checks for numbers, comparisons, and distinct versions.
    if not MEASUREMENT.search(prompt) and not re.search(r"\b(?:compare|than|versus|vs)\b", prompt):
        heading = set(tokens(" ".join(pages[0]["text"].splitlines()[:2]))) if pages else set()
        names -= {w for w in heading if w.isalpha() and len(w) > 2}
    # PDFs sometimes join adjacent parts of model names (including subscripts).
    # Allow those specific joins without accepting a different version number.
    required_names = []
    for name in sorted(names):
        variants = {name}
        for other in names - {name}:
            for pair in ((name, other), (other, name)):
                if " ".join(pair) in topic.lower():
                    variants.add("".join(pair))
        pattern = "|".join(re.escape(part) for part in sorted(variants))
        required_names.append(re.compile(rf"\b(?:{pattern})\b", re.I))
    plural = re.search(r"^(?:which|what) \w{3,}s\b", prompt)
    pairs = set(zip(terms, terms[1:]))
    listing = re.search(
        r"\b(?:sizes|variants|versions|types|kinds|categories|stages|steps)\b", prompt
    )
    # Cheap full-paper scan recovers exact terms outside the highest ranked
    # windows, including sentences split across windows. Only embed finalists.
    windows = [h.passage for h in index.search(query, "bm25", 8)]
    rows = []
    counts = Counter()
    for s in sentences(pages, include_appendix=True):
        if len(s.text) > 600 or s.text.isupper():
            continue
        t = readable(s.text)
        words = _terms(t)
        context = pages[s.page_number - 1]["text"][max(0, s.char_start - 650) : s.char_end].lower()
        if any(not name.search(context) and not name.search(t) for name in required_names):
            continue
        if shape and not shape(t):
            continue
        if not accepts(t, words, context) or not supports_question(topic, t):
            continue
        if len(re.findall(r"\d+\.\d+", t)) >= 6 or re.search(
            r"(?i)\bwe thank\b|^[A-Z]\d+: |"
            r"^(?:\d+ )?(?:extended data )?(?:fig(?:ure)?\.?|table) \d+",
            t,
        ):
            continue
        counts.update(set(words))
        rows.append((s, t, words))
    if not rows:
        return []
    weights = {w: 1 + math.log((len(rows) + 1) / (counts[w] + 1)) for w in terms}
    total = sum(weights.values()) or 1
    candidates = []
    for s, t, words in rows:
        shared = set(words) & weights.keys()
        overlap = sum(weights[w] for w in sorted(shared)) / total
        phrase = bool(pairs.intersection(zip(words, words[1:])))
        local = any(
            s.page_number == p.page_number
            and s.char_start < p.char_end
            and s.char_end > p.char_start
            for p in windows
        )
        score = 0.65 * overlap + 0.17 * phrase + 0.08 * local
        # Give credit for answering the requested relation. A comparison with
        # a training corpus is not evidence that the corpus was actually used.
        if "classify" in terms and "classify" in words:
            score += 0.32
        if "period" in terms and re.search(r"\bperiod of " + QUANTITY, t, re.I):
            score += 0.32
        if re.match(r"what (?:kind|type) of ", prompt):
            if re.search(r"\b(?:consists? of|is an?|are an?|using an?|known as)\b", t, re.I):
                score += 0.28
            if re.search(r"(?i)\b(?:prior|previous|earlier) (?:work|studies|research)\b", t):
                score -= 0.32
        if "published" in terms:
            if "published" not in words:
                continue
            if "originally" in terms and "originally" in words:
                score += 0.30
        if plural and "and" in tokens(t):
            score += 0.22
        if "designed to" in prompt or "purpose of" in prompt:
            if re.search(r"(?i)\b(?:designed|purpose|aim|propose|introduce|intended)\b", t):
                score += 0.3
        if prompt.startswith(("which ", "what ")) and "data" in terms:
            if re.search(
                r"(?i)\b(?:data ?set|data (?:from|source)|corpus|collect\w*|gather\w*)\b", t
            ):
                score += 0.32
            if re.search(r"(?i)\b(?:should|might|future|possible)\b", t):
                score -= 0.20
        if "dataset" in terms and re.search(
            r"(?i)\b(?:train(?:ed|ing)? on|we (?:have )?(?:used?|collect\w+)|"
            r"(?:corpus|dataset) consists)\b",
            t,
        ):
            score += 0.30
            # A statement about unnamed datasets does not identify one.
            if re.search(r"(?i)\b(?:various|several|multiple|different) (?:corpora|datasets)\b", t):
                score -= 0.35
        if "start" in terms and "from" in prompt.split():
            if not re.search(r"(?i)\b(?:start\w*|begin\w*|initial\w*|(?:from|on) an?)\b", t):
                continue
        if "training" in terms and "tuning" not in terms and re.search("fine[ -]?tun", t, re.I):
            score -= 0.38
        if (
            prompt.startswith("how ")
            and "measure" in terms
            and re.search(r"(?i)\b(?:defined as|measured by|ratio of|calculate\b.+\bas)\b", t)
        ):
            score += 0.22
        if "measure" in terms and re.search(
            r"(?i)\b(?:sampl(?:e|ed|ing)|query|record(?:ed)?|measur(?:e|ed))\b", t
        ):
            score += 0.22
        if prompt.startswith("when ") and re.search(r"\b(?:if|whenever|when)\b", t, re.I):
            score += 0.18
        if listing and listing[0] in t.lower() and ":" in t:
            score += 0.7
        if prompt.startswith("why ") and re.search(
            r"(?i)\b(?:because|since|due to|lack|reason|therefore)\b", t
        ):
            score += 0.23
        if not t[:1].isupper() or not t.endswith((".", "!", "?")):
            score -= 0.14
        if re.search(r"(?i)\b(?:see|shown in) (?:figure|table)|\bcontribut(?:ed|ions)", t):
            score -= 0.25
        candidates.append((score, s, t, overlap))
    if not candidates:
        return []
    candidates.sort(key=lambda row: -row[0])
    candidates = candidates[:24]
    vectors = index.encoder.encode([topic, query] + [row[2] for row in candidates])
    vectors /= np.maximum(np.linalg.norm(vectors, axis=1, keepdims=True), 1e-12)
    similarity = vectors[2:] @ vectors[0]
    contextual = vectors[2:] @ vectors[1]
    ranked = []
    for i, (score, s, t, overlap) in enumerate(candidates):
        meaning = 0.8 * similarity[i] + 0.2 * contextual[i]
        if meaning < 0.27 and overlap < 0.7 and score < 0.80:
            continue
        # Allow semantic paraphrases in small passages without forcing literal overlap.
        if not overlap and not follow and meaning < (0.33 if len(rows) <= 6 else 0.5):
            continue
        if meaning + score >= 0.47 or meaning >= 0.60 or (len(rows) <= 6 and meaning >= 0.33):
            ranked.append((meaning + score, s))
    ranked.sort(key=lambda row: -row[0])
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
    years = set(re.findall(r"\b(?:19|20)\d{2}\b", prompt))
    if years:
        candidates = [c for c in candidates if years.issubset(tokens(c.text))]
    if not candidates:
        return []
    result = line(candidates[0])
    text = result["text"]
    # Some PDF layouts leave a dangling cross-reference or a citation year.
    # Clean the display only. The exact original range remains available.
    text = re.sub(r" shown in Fig\.$", ".", text)
    text = re.sub(r"^\((?:19|20)\d{2}\) report(?:ed)? that ", "", text)
    result["text"] = text
    # A topic match alone does not establish a number, attribution or price.
    for intent, evidence in (
        (r"\bpass rate\b", r"pass|success rate"),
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
        # A phrase occurring verbatim may still be the wrong subject. Keep its context.
        result["focus"] = phrase
    return [result]
