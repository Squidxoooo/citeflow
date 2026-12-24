"""Turn paper evidence into short replies. Keep every citation on its original page."""

import re
from dataclasses import asdict
from itertools import chain

from citeflow.brief import GLOSSARY
from citeflow.paper_text import STOP, line, readable, sentences
from citeflow.retrieval import tokens

SIMPLER = re.compile(
    r"(?:explain|say|put|make|rephrase|simplify|break down)(?: (?:it|that|this|your answer))?"
    r"(?: (?:again|down|more simply|simpler|for (?:me|a beginner)|like i(?: m| am)? \d+))?"
    r"|what does (?:that|this) mean|in (?:simpler|simple) words|simpler|eli5"
)
DEFINE = re.compile(
    r"(?:what (?:is|s|are) |define |explain |what does |what do you mean by )"
    r"(?:an? |the )?(.{1,70}?)(?: mean| stand for)?"
)
TERMS = {
    **{" ".join(tokens(term)): text for term, text in GLOSSARY.items()},
    "multimodal": "Multimodal means handling different kinds of data, like text and images.",
    "epsilon": "In clustering, epsilon sets how close two points must be to count as neighbors.",
    "benchmark": "A benchmark is a standard test used to compare systems on the same task.",
    "self attention": (
        "Self-attention lets each part of a sequence weigh how much the other parts matter. "
        "For example, a word can use the words around it to help determine its meaning."
    ),
    "fine tuning": "Fine-tuning means training an existing model further for a particular task.",
    "ablation": (
        "An ablation test removes or changes part of a system to see how much that part matters."
    ),
    "corpus": "A corpus is a collection of texts used for study or training.",
    "pre training": (
        "Pre-training is the first stage of learning from data, before adapting to a specific task."
    ),
    "zero shot": "Zero-shot means trying a task without first seeing worked examples of that task.",
}
DURATION = re.compile(r"\b[\d,.]+ (?:hours?|minutes?|days?|seconds?|weeks?|months?|years?)\b", re.I)
SHORTEN = (
    (r"^The authors (?:present|introduce|propose) ([\w.+-]+), (an? .+)", r"\1 is \2"),
    (
        r"^Our most capable model, (.+?), achieves new state-of-the-art results in ",
        r"\1 set a new best score on ",
    ),
    (r"^We (?:find|found|show|observe|observed) that ", ""),
    (
        r"^We (trained|used|measured|compared|tested|evaluated|collected|asked|built) ",
        r"The researchers \1 ",
    ),
    (r"^We (use|train|measure|compare|test|evaluate|collect|ask|build) ", r"The researchers \1 "),
    (
        r"\bmultimodal models developed at ([\w.-]+)\.$",
        r"AI models from \1 that handle different kinds of data.",
    ),
    (r"\bhighly capable AI models\b", "AI models"),
    (r"\bbenchmarks we report on\b", "tests in the paper"),
    (r"\bjointly across\b", "together on"),
    (r"\bhighly capable multimodal models\b", "AI models that handle different kinds of data"),
    (r"\bmultimodal models\b", "models that handle several types of data"),
    (
        r"\bclusters of varying densities\b",
        "groups of points that are packed together at different densities",
    ),
    (r"\bbe more robust to parameter selection\b", "be less sensitive to the settings you choose"),
    (r"\bfor the purpose of\b", "for"),
    (r"\butili[sz]es\b", "uses"),
    (r"\butili[sz]ed\b", "used"),
    (r"\bdemonstrates that\b", "shows that"),
    (r"\bin order to\b", "to"),
    (r"\bon-device applications\b", "apps that run directly on a device"),
    (r"\bLLMs\b", "Large language models"),
    (r"\bcausal understanding\b", "understanding cause and effect"),
    (r"\bcounterfactual reasoning\b", "working out what would happen if things were different"),
    (r"\blogical deduction\b", "drawing logical conclusions"),
    (r"\bexam benchmarks\b", "exam-style tests"),
)


def _plain(text):
    # Keep measurements, comparisons, scope, uncertainty and negations together.
    for pattern, replacement in SHORTEN:
        text = re.sub(pattern, replacement, text)
    return text[0].upper() + text[1:] if text[:1].islower() and text[1:2].islower() else text


def _simple_sentence(text):
    # Reduce long enumerations only when they follow an explicit aggregate.
    if re.search(r"\d+ (?:of|out of) \d+ ", text):
        text = re.sub(r", including \d+ of \d+ .+$", ".", text)
    text = re.sub(
        r"^The authors propose (?:a |an )?[^,]+ architecture, the ([\w-]+), "
        r"based solely on (.+?), dispensing with (.+?) entirely\.$",
        r"The \1 relies only on \2. It doesn’t need \3.",
        text,
    )
    text = re.sub(
        r"^It performs ([\w.-]+) over varying epsilon values "
        r"and integrates .+?stability over epsilon\.$",
        r"It runs \1 with different distance settings, then looks for groups "
        "that stay stable across settings.",
        text,
    )
    text = re.sub(
        r"^([\w.-]+) can find clusters of varying densities \(unlike ([\w.-]+)\), "
        r"and be more robust to parameter selection\.$",
        r"Unlike \2, \1 can spot both dense and spread-out groups in the same data. "
        "It can also be less sensitive to the settings you choose.",
        text,
    )
    text = re.sub(
        r"^We find (.+?) achieves an accuracy of ([\d.]+)%, an advance over "
        r"(.+?) which scores ([\d.]+)%, (.+)$",
        r"\1 scored \2% compared with \4% for \3, \5",
        text,
    )
    text = re.sub(
        r"^([\w .-]+), our first version, comes in (.+?) sizes: ", r"\1 has \2 sizes. ", text
    )
    text = text.replace("for highly-complex tasks", "for complex tasks").replace(
        "for enhanced performance and deployability at scale", "for large-scale use"
    )
    text = re.sub(
        r"^LLMs also struggle with tasks requiring high-level reasoning abilities like (.+?) "
        r"even though they achieve impressive performance on exam benchmarks\.$",
        r"Even when language models score well on exams, they can struggle with \1.",
        text,
    )
    return _plain(text)


def _prior(pages, anchors):
    """Reconstruct prior evidence from this paper, never accept chat prose as evidence."""
    # Require whole sentences. A clipped range could remove a qualifier or negation.
    pending = {(r.page_number, r.char_start, r.char_end) for r in anchors}
    if not pending:
        return []
    found = {}
    for item in sentences(pages, include_appendix=True):
        key = item.page_number, item.char_start, item.char_end
        if key in pending:
            found[key] = item
            pending.remove(key)
            if not pending:
                break
    order = [(r.page_number, r.char_start, r.char_end) for r in anchors]
    return [found[key] for key in order if key in found]


def _definition(term, sources):
    # General definitions are labeled separately. The citation is an example of the term.
    key = term if term in TERMS else term.removesuffix("s")
    if key not in TERMS:
        return None
    for s in sources:
        words = " ".join(tokens(s.text))
        if not re.search(rf"\b{re.escape(key)}s?\b", words):
            continue
        if key == "epsilon" and not re.search(r"cluster|dbscan", words):
            continue
        return [{"text": TERMS[key], "source": asdict(s), "glossary": True}]
    return None


def _expansion(term, pages):
    """An acronym question needs an explicit expansion, not a sentence about its use."""
    subject = re.escape(term)
    direct = re.compile(
        rf"\b({subject})(?:, which)? (?:stands for|is short for|is an acronym for) "
        r"([^.;:()]{3,120})(?=[.;:(,]|$)",
        re.I,
    )
    parenthetical = re.compile(rf"\(({subject})\)", re.I)
    for s in sentences(pages, include_appendix=True):
        text = readable(s.text)
        if m := direct.search(text):
            name, expansion = m.groups()
            expansion = expansion.split(",")[0].strip()
        elif m := parenthetical.search(text):
            name = m[1]
            # Work back from the brackets and verify initials. Don't treat a
            # parenthesized label, statistic or unrelated name as a definition.
            before = text[: m.start()].rstrip()
            words = list(re.finditer(r"[^\W_]+", before))
            # Mixed-case abbreviations sometimes include more than one
            # letter per word. Match each uppercase initial and its lowercase
            # continuation against one complete word prefix, in order.
            parts = re.findall(r"[A-Z][a-z]*|[0-9]", name)
            if len(parts) < 2 or "".join(parts) != name:
                continue
            for word in reversed(words[-(len(parts) + 4) :]):
                if word[0] in {"of", "and", "the", "for", "from", "in"}:
                    continue
                if not word[0].lower().startswith(parts[-1].lower()):
                    break
                parts.pop()
                if not parts:
                    break
            if parts:
                continue
            expansion = before[word.start() :]
        else:
            continue
        return [dict(line(s), text=f"{name} stands for {expansion}.", focus=expansion)]
    return []


def _match_definition(term, sources):
    """Prefer definitions in the introduction over references to the same name later."""
    subject = r"\b" + re.escape(term) + r"\b"
    for s in sources:
        text = readable(s.text)
        if not re.search(subject, " ".join(tokens(text))):
            continue
        if re.search(
            rf"(?i)^(?:the )?{subject}(?:, [^,]+,)? (?:is|are|refers to|means|can find|uses) "
            rf"|^(?:the authors|we) (?:introduce|present|propose) (?:the )?{subject}, "
            rf"|^(?:the )?{subject}, (?:also |sometimes )?(?:called|known as) ",
            text,
        ) or re.search(rf"(?i)\({re.escape(term)}\) (?:is|refers to) ", text):
            return [line(s)]
    return None


SOURCE_REQUEST = re.compile(
    r"(?:where (?:does (?:it|the paper) say (?:that|this)|did you (?:find|get) (?:this|that))"
    r"|(?:show me |give me )?(?:the |your )?(?:source|citation|evidence)(?: for (?:that|this))?"
    r"|(?:on )?(?:which|what) page(?: is (?:that|this)(?: on)?)?)"
)


def cited_context(pages, anchors, *, next_sentence):
    """Resolve a source request or continue the last answer within the same paragraph."""
    prior = _prior(pages, anchors)
    if not next_sentence:
        return [{"source": asdict(s), "text": " ".join(s.text.split())} for s in prior]
    if not prior:
        return []
    # A second search on a generic follow-up often jumps to an unrelated experiment.
    # Require both adjacency and a topical link to a complete previous sentence.
    previous = None
    for item in sentences(pages, include_appendix=True):
        if previous in prior and item not in prior and item.page_number == previous.page_number:
            gap = pages[item.page_number - 1]["text"][previous.char_end : item.char_start]
            shared = (set(tokens(previous.text)) & set(tokens(item.text))) - STOP
            if (
                not gap.strip()
                and not re.search(r"\n\s*\n", gap)
                and any(len(t) > 3 for t in shared)
                and item.text.endswith((".", "!", "?"))
                and len(item.text) <= 420
            ):
                return [line(item)]
        previous = item
    return []


def direct_reply(pages, prompt, anchors):
    """Resolve explicit follow-ups and questions with strong structural evidence."""
    acronym = re.fullmatch(
        r"(?:what does (\w{2,18}) stand for|(?:what is )?(?:the )?full form of (\w{2,18}))",
        prompt,
    )
    if acronym:
        return _expansion(acronym[1] or acronym[2], pages)
    simpler = SIMPLER.fullmatch(prompt)
    selecting = re.match(r"^(?:which (?:one|of (?:these|them))|what about) ", prompt)
    definition = DEFINE.fullmatch(prompt)
    prior = _prior(pages, anchors) if simpler or selecting or definition else []
    if prior and simpler:
        return [line(s) for s in prior]
    listed = re.fullmatch(
        r"(?:what are|which are|list|what s) (?:the )?(?:different )?"
        r"(sizes|versions|types|variants|stages|steps|categories) (?:of|in|for) (.+)",
        prompt,
    )
    if listed:
        kind, name = listed.groups()
        for s in sentences(pages):
            if ":" not in s.text or kind not in s.text.lower():
                continue
            if re.search(rf"\b{re.escape(name)}\b", " ".join(tokens(s.text.split(":")[0]))):
                return [line(s)]
    if prior and selecting:
        hints = set(tokens(prompt)) - set(
            "which one of these them what about the a on is it for runs can be used".split()
        )
        if hints & {"not", "never", "cannot", "without", "doesn", "isn"}:
            return []
        if hints & {"phone", "mobile", "smartphone", "device"}:
            hints.update({"mobile", "smartphone", "on-device"})
        for s in prior:
            value = readable(s.text)
            if ":" not in value:
                continue
            options = re.split(r", (?:and )?|; ", value.split(":", 1)[1])
            hits = [p for p in options if hints & (set(tokens(p)) | set(p.lower().split()))]
            if len(hits) == 1 and len(options) > 1 and re.match(r"^[\w.-]+ for ", hits[0]):
                name, use = hits[0].rstrip(".").split(" for ", 1)
                return [
                    {
                        "text": f"{name} is the one listed for {use}.",
                        "focus": name,
                        "source": asdict(s),
                    }
                ]
            if hits and len(options) > 1:
                return []
    if definition and not re.match(
        r"^(?:this|that|it|paper|pdf|document|article|study|report)\b", definition[1]
    ):
        term = definition[1]
        if term in TERMS or term.removesuffix("s") in TERMS:
            return _definition(term, chain(prior, sentences(pages, include_appendix=True)))
        if len(term.split()) <= 5:
            return _match_definition(term, sentences(pages, include_appendix=True))
    if re.fullmatch(
        r"how long (?:did (?:the )?training take|were (?:the )?models? trained(?: for)?)", prompt
    ):
        results = []
        for s in sentences(pages):
            text = readable(s.text)
            if (
                DURATION.search(text)
                and re.search(r"\b(?:we trained|were trained for|training took)\b", text, re.I)
                and not re.search(r"per step|each (?:training )?step", text, re.I)
            ):
                results.append(line(s))
        return results[:2] or None
    return None


def _simplify_again(text):
    text = re.sub(
        r"^For (?:the )?(pre-training|training|testing|validation) (?:corpus|data|dataset),? "
        r"(?:we|the authors) (?:use|used) (.+)\.$",
        r"The researchers used \2 for \1.",
        text,
        flags=re.I,
    )
    text = re.sub(
        r"^(?:We|The authors|The researchers) (?:perform|performed|conduct|conducted) "
        r"ablation (?:experiments|studies) (?:on|over) (.+?) to (?:better )?understand "
        r"their relative importance\.$",
        r"The researchers changed \1 to see which parts mattered most.",
        text,
    )
    text = re.sub(
        r"^The authors introduce (an? [^,]{2,55}) called ([\w-]+), "
        r"which stands for (.+)\.$",
        r"\2 is \1. Its name stands for \3.",
        text,
    )
    text = re.sub(
        r"^The authors evaluate the performance of (.+?) on ",
        r"The researchers tested \1 on ",
        text,
    )
    text = text.replace("a number of facets of ", "several parts of ")

    # Keep what was measured and the denominator when shortening a result.
    text = re.sub(
        r"^(.+?) set a new best score on (\d+) of (\d+) tests in the paper\.$",
        r"\1 did better than earlier systems on \2 out of \3 tests.",
        text,
    )
    text = re.sub(
        r"^Even when language models score well on exams, they can struggle with (.+)\.$",
        r"A high exam score doesn’t mean the model can reliably reason through things like \1.",
        text,
    )
    text = text.replace("drawing logical conclusions", "following a chain of reasoning")
    text = text.replace("understanding cause and effect", "figuring out what caused something")
    text = text.replace(
        "working out what would happen if things were different", "answering “what if” questions"
    )
    text = text.replace("apps that run directly on a device", "apps running on the device itself")
    text = text.replace("different kinds of data", "more than one type of input")
    text = re.sub(
        r"^It runs (.+?) with different distance settings, then looks for groups "
        r"that stay stable across settings\.$",
        r"It changes the distance setting in \1 to see which groups stay together.",
        text,
    )
    return text


def simpler_reply(lines):
    """Offer a follow-up only when we have a clearer version or a term to explain."""
    for item in lines:
        if item.get("glossary") or item.get("focus"):
            continue
        short = _simplify_again(item["text"])
        if short != item["text"]:
            return [{**item, "text": short}]
    for item in lines:
        if item.get("glossary") or item.get("focus"):
            continue
        words = " ".join(tokens(item["text"]))
        for key in sorted(TERMS, key=len, reverse=True):
            if re.search(rf"\b{re.escape(key)}s?\b", words):
                source = item["source"]
                if re.search(rf"\b{re.escape(key)}s?\b", " ".join(tokens(source["text"]))):
                    return [{"text": TERMS[key], "source": source, "glossary": True}]
    return []


def compose(lines, prompt):
    """Answer first, keep the quoted evidence available through its page link."""
    result = []
    for original in lines:
        item = original.copy()
        if item.get("glossary"):
            result.append(item)
            continue
        text = item["text"]
        focus = item.get("focus", "")
        if focus and re.fullmatch(r"\d+(?:\.\d+)?%?", focus) and prompt.startswith("how many"):
            amount = re.search(rf"\b{re.escape(focus)} (?:out )?of \d+ [\w-]+", text)
            if amount and not re.search(
                r"(?i)\b(?:not|less|more|up to|about|at least)\b", text[: amount.start()]
            ):
                item["focus"] = amount[0]
        item["text"] = _simple_sentence(text)
        if item["text"] and not any(r["text"] == item["text"] for r in result):
            result.append(item)
    if SIMPLER.fullmatch(prompt):
        return simpler_reply(result) or result
    return result
